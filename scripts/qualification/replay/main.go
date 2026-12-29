// Copy one existing record back to the same isolated topic, preserving key and value.
package main

import (
	"context"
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
	topic := os.Args[1]
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	const host = "127.0.0.1:19092"
	conn, e := kafka.DialLeader(ctx, "tcp", host, topic, 0)
	check(e)
	end, e := conn.ReadLastOffset()
	check(e)
	check(conn.Close())
	r := kafka.NewReader(kafka.ReaderConfig{Brokers: []string{host}, Topic: topic, Partition: 0})
	defer r.Close()
	check(r.SetOffset(max(0, end-3)))
	m, e := r.ReadMessage(ctx)
	check(e)
	for m.Offset < end-1 && string(m.Key) != os.Args[2] {
		m, e = r.ReadMessage(ctx)
		check(e)
	}
	fmt.Printf("replay topic=%s offset=%d key=%q value=%s\n", topic, m.Offset, m.Key, m.Value)
	if string(m.Key) != os.Args[2] {
		panic("unexpected tail")
	}
	w := kafka.Writer{Addr: kafka.TCP(host), RequiredAcks: kafka.RequireAll, BatchSize: 1, MaxAttempts: 1}
	defer w.Close()
	check(w.WriteMessages(ctx, kafka.Message{Topic: topic, Key: m.Key, Value: m.Value}))
}
