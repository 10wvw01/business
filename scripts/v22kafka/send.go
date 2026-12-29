// A persistent synchronous producer. Each line is a topic and one or more session IDs.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"github.com/segmentio/kafka-go"
	"os"
	"strings"
	"time"
)

func main() {
	w := &kafka.Writer{Addr: kafka.TCP("127.0.0.1:19092"), RequiredAcks: kafka.RequireAll, BatchTimeout: time.Millisecond, MaxAttempts: 1}
	defer w.Close()
	in := bufio.NewScanner(os.Stdin)
	for in.Scan() {
		fields := strings.Fields(in.Text())
		if len(fields) < 2 {
			panic("topic and session required")
		}
		var msgs []kafka.Message
		for _, key := range fields[1:] {
			data, _ := json.Marshal(map[string]any{"object_type": "SessionDataA", "data": map[string]any{"SessionID": key, "Payload": []byte("pheromone")}})
			msgs = append(msgs, kafka.Message{Topic: fields[0], Key: []byte(key), Value: data})
		}
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		start := time.Now().UnixNano()
		err := w.WriteMessages(ctx, msgs...)
		cancel()
		fmt.Println(start, time.Now().UnixNano(), err)
	}
	if err := in.Err(); err != nil {
		panic(err)
	}
}
