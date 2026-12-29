package business

import (
	"errors"
	"fmt"
	"net"
	"syscall"
	"testing"

	"github.com/segmentio/kafka-go"
)

func TestTransientFetch(t *testing.T) {
	err := fmt.Errorf("failed to dial: %w", &net.OpError{Op: "dial", Err: syscall.ECONNREFUSED})
	if !transientFetch(err) || !transientFetch(kafka.LeaderNotAvailable) || transientFetch(kafka.TopicAuthorizationFailed) || transientFetch(errors.New("invalid")) {
		t.Fatal("incorrect fetch retry classification")
	}
}
