// Package main initializes the test bucket and independently checks both stored objects.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"time"

	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

func check(err error) {
	if err != nil {
		panic(err)
	}
}
func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	client, err := minio.New(os.Getenv("TEST_MINIO"), &minio.Options{Creds: credentials.NewStaticV4(os.Getenv("MINIO_ACCESS_KEY"), os.Getenv("MINIO_SECRET_KEY"), ""), Secure: false})
	check(err)
	bucket := os.Getenv("BUCKET")
	if len(os.Args) == 1 {
		ok, err := client.BucketExists(ctx, bucket)
		check(err)
		if !ok {
			check(client.MakeBucket(ctx, bucket, minio.MakeBucketOptions{}))
		}
		return
	}
	for i, key := range os.Args[2:] {
		o, e := client.GetObject(ctx, bucket, key, minio.GetObjectOptions{})
		check(e)
		info, e := o.Stat()
		check(e)
		b, e := io.ReadAll(io.LimitReader(o, 4096))
		check(e)
		check(o.Close())
		var v struct {
			SessionID       string
			Payload, Result []byte
		}
		check(json.Unmarshal(b, &v))
		typ := []string{"SessionDataA", "ResultDataB"}[i]
		if v.SessionID != os.Args[1] || info.Metadata.Get("X-Amz-Meta-Object_Type") != typ || int64(len(b)) != info.Size ||
			(i == 0 && !bytes.Equal(v.Payload, []byte("pheromone"))) || (i == 1 && !bytes.Equal(v.Result, []byte("PHEROMONE"))) {
			panic("object mismatch")
		}
		fmt.Printf("bucket=%s key=%s type=%s session=%s bytes=%d request=%s content_match=true\n", bucket, key, typ, v.SessionID, len(b), info.Metadata.Get("X-Amz-Meta-Request_Id"))
	}
}
