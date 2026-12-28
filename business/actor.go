package business

import (
	"context"
	"errors"
	"fmt"
	c "github.com/10wvw01/node-scheduler/common/contract"
	api "github.com/10wvw01/node-scheduler/pkg/taskapi"
	"log"
	"os"
	"time"
)

type completion struct {
	id string
	at time.Time
}
type Actor struct {
	sdk  *api.DataSDK
	done chan completion
}

func NewActor() *Actor                        { return &Actor{done: make(chan completion, 1)} }
func (a Actor) Bind(s *api.DataSDK) api.Actor { a.sdk = s; return &a }
func (a *Actor) OnMessage(m api.Message) {
	n, ok := m.Msg.(*ResultNotify)
	if !ok || n == nil || n.SessionID == "" || n.Code != 0 || len(m.Objs) != 1 {
		panic("unexpected message")
	}
	var result ResultDataB
	if a.sdk.Get(m.Objs[0], &result) != nil || result.SessionID != n.SessionID || string(result.Result) != "PHEROMONE" {
		panic("invalid result")
	}
}
func (a *Actor) Completed(m api.Message, at time.Time) {
	c.Point("T17", "session=%s", m.Msg.(*ResultNotify).SessionID)
	select {
	case a.done <- completion{m.Msg.(*ResultNotify).SessionID, at}:
	default:
		panic("unexpected session")
	}
}

// The sample accepts a local benchmark command from kubectl exec.
func (a *Actor) Run(ctx context.Context, sdk func() *api.DataSDK) {
	for ctx.Err() == nil {
		time.Sleep(100 * time.Millisecond)
		s := sdk()
		if s == nil {
			continue
		}
		b, e := os.ReadFile("/tmp/run")
		if e != nil {
			continue
		}
		os.Remove("/tmp/run")
		var round string
		var count int
		if _, e = fmt.Sscan(string(b), &round, &count); e != nil || count < 1 || count > 10000 {
			continue
		}
		log.Printf("start_round=%s", round)
	samples:
		for i := range count {
			id := fmt.Sprintf("%s-%d", round, i)
			c.Point("T01", "session=%s", id)
			start := time.Now()
			ref, e := s.Put(SessionDataA{id, []byte("pheromone")})
			var n *api.NotifyError
			if e != nil {
				log.Printf("put error=%v", e)
				if !errors.As(e, &n) {
					break
				}
			}
			timeout := time.After(5 * time.Second)
		await:
			for {
				select {
				case got := <-a.done:
					if got.id != id {
						log.Printf("late_session=%s", got.id)
						continue
					}
					log.Printf("metric=e2e ns=%d session=%s ref=%s", got.at.Sub(start), id, ref.Bucket+"/"+ref.ObjectKey)
					break await
				case <-timeout:
					log.Printf("timeout session=%s", id)
					break samples
				case <-ctx.Done():
					return
				}
			}
		}
		log.Printf("end_round=%s", round)
	}
}
