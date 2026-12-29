package business

import (
	"context"
	"encoding/json"
	"log"
	"os"
	"time"

	api "github.com/10wvw01/node-scheduler/pkg/taskapi"
)

// Actor is maintained by the framework, not by application authors. Runtime SDK
// loads and executes user SO functions and calls this generic callback adapter.
type Actor struct {
	cancel context.CancelFunc
	failure chan error
}

func NewActor(cancel context.CancelFunc) *Actor {
	return &Actor{cancel: cancel, failure: make(chan error, 1)}
}

func (a *Actor) Bind(*api.DataSDK) api.Actor { return a }
func (a *Actor) OnMessage(m api.Message) {
	// Application-specific processing belongs in the SO; do not assume a
	// particular sample message type here.
	log.Printf("business callback received refs=%d", len(m.Objs))
}

func (a *Actor) Completed(m api.Message, at time.Time) {
	if os.Getenv("KAFKA_EXPERIMENT_TRACE") != "1" {
		log.Printf("callback_complete refs=%d", len(m.Objs))
		return
	}
	payload, err := json.Marshal(m.Msg)
	if err != nil { log.Printf("callback encode error=%v", err); return }
	refs, _ := json.Marshal(m.Objs)
	log.Printf("callback_complete payload=%s refs=%s at_unix_ns=%d", payload, refs, at.UnixNano())
}

func (a *Actor) fail(err error) {
	select { case a.failure <- err: default: }
	log.Printf("business ingress stopped: %v", err)
	if a.cancel != nil { a.cancel() }
}

func (a *Actor) Error() error {
	select { case err := <-a.failure: return err; default: return nil }
}
