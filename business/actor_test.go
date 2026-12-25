package business

import (
	"github.com/10wvw01/node-scheduler/pkg/taskapi"
	"testing"
	"time"
)

func TestCompletion(t *testing.T) {
	a := NewActor()
	now := time.Now()
	a.Completed(taskapi.Message{Msg: &ResultNotify{SessionID: "abc"}}, now)
	got := <-a.done
	if got.id != "abc" || got.at != now {
		t.Fatal(got)
	}
}
