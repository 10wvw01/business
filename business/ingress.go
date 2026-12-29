package business

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"os"
	"strings"
	"time"

	"github.com/10wvw01/data-pool/pkg/datasdk"
	c "github.com/10wvw01/node-scheduler/common/contract"
	api "github.com/10wvw01/node-scheduler/pkg/taskapi"
	"github.com/asynkron/protoactor-go/actor"
	"github.com/segmentio/kafka-go"
)

// Input is the Kafka ingress contract. Data must be a JSON object of a type
// registered in app.json. The caller cannot forge SourceContext.
type Input struct {
	ObjectType string          `json:"object_type"`
	Data       json.RawMessage `json:"data"`
}

func decodeInput(value []byte) (Input, error) {
	var input Input
	if json.Unmarshal(value, &input) != nil || strings.TrimSpace(input.ObjectType) == "" ||
		!json.Valid(input.Data) || !bytes.HasPrefix(bytes.TrimSpace(input.Data), []byte("{")) {
		return input, errors.New("INVALID_INPUT")
	}
	return input, nil
}

type putRequest struct {
	sdk   *api.DataSDK
	input Input
}
type putResult struct {
	ref api.ObjRef
	err error
}

// IngressActor handles the first write; Kafka polling remains outside the
// mailbox so no network polling blocks the actor receive loop.
type IngressActor struct{}

func (*IngressActor) Receive(ctx actor.Context) {
	switch m := ctx.Message().(type) {
	case putRequest:
		ref, err := datasdk.PutRaw(m.sdk, m.input.ObjectType, m.input.Data)
		ctx.Respond(putResult{ref, err})
	}
}

func (a *Actor) Run(ctx context.Context, sdk func() *api.DataSDK) {
	if err := a.consume(ctx, sdk); err != nil && ctx.Err() == nil {
		a.fail(err)
	}
}

// Only retry a failed fetch. After PutRaw starts, a timeout may already
// represent a committed object, so the write path must never use this retry.
func transientFetch(err error) bool {
	var network net.Error
	var broker kafka.Error
	if errors.As(err, &broker) {
		return broker.Temporary()
	}
	return errors.As(err, &network) || errors.Is(err, io.ErrUnexpectedEOF)
}

func (a *Actor) consume(ctx context.Context, sdk func() *api.DataSDK) error {
	brokers := strings.Split(os.Getenv("KAFKA_BROKERS"), ",")
	topic, group := os.Getenv("KAFKA_INPUT_TOPIC"), os.Getenv("KAFKA_INPUT_GROUP")
	if brokers[0] == "" || topic == "" || group == "" {
		return errors.New("KAFKA_BROKERS, KAFKA_INPUT_TOPIC, KAFKA_INPUT_GROUP required")
	}
	sys := actor.NewActorSystem()
	defer sys.Shutdown()
	pid, err := sys.Root.SpawnNamed(actor.PropsFromProducer(func() actor.Actor { return &IngressActor{} }), "business-ingress-actor")
	if err != nil {
		return err
	}
	defer sys.Root.Stop(pid)
	reader := kafka.NewReader(kafka.ReaderConfig{
		Brokers: brokers, Topic: topic, GroupID: group,
		MinBytes: 1, MaxBytes: 4 << 20, MaxWait: 20 * time.Millisecond,
		CommitInterval: 0, StartOffset: kafka.FirstOffset,
	})
	defer reader.Close()
	log.Printf("kafka ingress subscribed topic=%s group=%s", topic, group)
	for ctx.Err() == nil {
		// Preserve the real runtime identity for callback routing.
		for sdk() == nil {
			if !pause(ctx) {
				return ctx.Err()
			}
		}
		msg, err := reader.FetchMessage(ctx)
		if err != nil && ctx.Err() == nil && transientFetch(err) {
			log.Printf("kafka ingress retry fetch error=%v", err)
			if !pause(ctx) {
				return ctx.Err()
			}
			continue
		}
		if err != nil {
			return err
		}
		if os.Getenv("KAFKA_EXPERIMENT_TRACE") == "1" {
			c.Point("ingress", "session=%q", msg.Key)
		}
		input, err := decodeInput(msg.Value)
		if err != nil {
			log.Printf("kafka ingress invalid partition=%d offset=%d", msg.Partition, msg.Offset)
		} else {
			s := sdk()
			for s == nil {
				if !pause(ctx) {
					return ctx.Err()
				}
				s = sdk()
			}
			value, err := sys.Root.RequestFuture(pid, putRequest{s, input}, 30*time.Second).Result()
			if err != nil {
				return fmt.Errorf("ingress uncertain offset=%d: %w", msg.Offset, err)
			}
			result, ok := value.(putResult)
			if !ok {
				return errors.New("INVALID_ACTOR_REPLY")
			}
			if result.err != nil {
				// Invalid object is rejected before storage. Other errors may
				// mean MinIO committed: stop rather than blindly repeat Put.
				if result.err.Error() != "INVALID_OBJECT" || result.ref.Valid() {
					return fmt.Errorf("ingress offset=%d ref=%+v: %w", msg.Offset, result.ref, result.err)
				}
				log.Printf("kafka ingress rejected offset=%d error=%v", msg.Offset, result.err)
			} else {
				log.Printf("kafka ingress stored key=%q partition=%d offset=%d ref=%s/%s", string(msg.Key), msg.Partition, msg.Offset, result.ref.Bucket, result.ref.ObjectKey)
			}
		}
		for {
			call, cancel := context.WithTimeout(ctx, 3*time.Second)
			err = reader.CommitMessages(call, msg)
			cancel()
			if err == nil {
				break
			}
			log.Printf("kafka ingress commit offset=%d error=%v", msg.Offset, err)
			if !pause(ctx) {
				return ctx.Err()
			}
		}
	}
	return ctx.Err()
}

func pause(ctx context.Context) bool {
	select {
	case <-ctx.Done():
		return false
	case <-time.After(100 * time.Millisecond):
		return true
	}
}
