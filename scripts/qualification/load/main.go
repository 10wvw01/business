// Isolated lab driver. Commands: session node rawPayloadBytes. No retries.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"github.com/segmentio/kafka-go"
	"os"
	"sync"
	"time"
)

const host = "127.0.0.1:19092"

func lag() {
	c := kafka.Client{Addr: kafka.TCP(host), Timeout: 3 * time.Second}
	for i := 1; i <= 3; i++ {
		for _, kind := range []string{"business-input", "pool-events"} {
			topic := fmt.Sprintf("%s-node%d", kind, i)
			group := fmt.Sprintf("business-ingress-node%d", i)
			if kind == "pool-events" {
				group = fmt.Sprintf("scheduler-smf-demo-node%d", i)
			}
			ctx, stop := context.WithTimeout(context.Background(), 4*time.Second)
			conn, err := kafka.DialLeader(ctx, "tcp", host, topic, 0)
			if err == nil {
				conn.SetDeadline(time.Now().Add(3 * time.Second))
				end, e := conn.ReadLastOffset()
				conn.Close()
				resp, er := c.OffsetFetch(ctx, &kafka.OffsetFetchRequest{GroupID: group, Topics: map[string][]int{topic: {0}}})
				if er == nil && e == nil && resp.Error == nil && len(resp.Topics[topic]) == 1 && resp.Topics[topic][0].Error == nil {
					off := resp.Topics[topic][0].CommittedOffset
					fmt.Println(time.Now().UnixNano(), topic, end, off, end-max(off, 0))
				} else {
					fmt.Println(time.Now().UnixNano(), topic, "unavailable", e, er)
				}
			} else {
				fmt.Println(time.Now().UnixNano(), topic, err)
			}
			stop()
		}
	}
}
func main() {
	if len(os.Args) > 1 {
		lag()
		return
	}
	w := kafka.Writer{Addr: kafka.TCP(host), RequiredAcks: kafka.RequireAll, BatchTimeout: time.Millisecond, BatchBytes: 20 << 20, MaxAttempts: 1}
	defer w.Close()
	var wg sync.WaitGroup
	scanner := bufio.NewScanner(os.Stdin)
	for scanner.Scan() {
		var key string
		var n, size int
		if _, e := fmt.Sscan(scanner.Text(), &key, &n, &size); e != nil || size < 1 || size > 10<<20 {
			panic("invalid input")
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			payload := make([]byte, size)
			if size == 9 {
				copy(payload, "pheromone")
			}
			v, _ := json.Marshal(map[string]any{"object_type": "SessionDataA", "data": map[string]any{"SessionID": key, "Payload": payload}})
			ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
			defer cancel()
			msg := kafka.Message{Topic: fmt.Sprintf("business-input-node%d", n), Key: []byte(key), Value: v}
			if override := os.Getenv("QUAL_TOPIC"); override != "" {
				msg.Topic = override
			}
			t := time.Now().UnixNano()
			e := w.WriteMessages(ctx, msg)
			fmt.Println(key, n, size, len(v), t, time.Now().UnixNano(), e)
		}()
	}
	wg.Wait()
}
