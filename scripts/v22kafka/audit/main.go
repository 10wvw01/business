// Read partition zero independently of the application's consumer groups.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"github.com/segmentio/kafka-go"
	"os"
	"time"
)

func check(e error) {
	if e != nil {
		panic(e)
	}
}
func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	const host = "127.0.0.1:19092"
	enc := json.NewEncoder(os.Stdout)
	for i := 1; i <= 3; i++ {
		for _, prefix := range []string{"business-input-node", "pool-events-node"} {
			topic := fmt.Sprint(prefix, i)
			c, e := kafka.DialLeader(ctx, "tcp", host, topic, 0)
			check(e)
			first, last, e := c.ReadOffsets()
			check(e)
			check(c.Close())
			fmt.Fprintln(os.Stderr, topic, first, last)
			r := kafka.NewReader(kafka.ReaderConfig{Brokers: []string{host}, Topic: topic, Partition: 0, MaxWait: 100 * time.Millisecond})
			check(r.SetOffset(first))
			for j := first; j < last; j++ {
				m, e := r.ReadMessage(ctx)
				check(e)
				if m.Offset != j {
					panic("unexpected offset")
				}
				check(enc.Encode(map[string]any{"topic": topic, "offset": j, "key": string(m.Key), "value": json.RawMessage(m.Value)}))
			}
			check(r.Close())
		}
	}
}
