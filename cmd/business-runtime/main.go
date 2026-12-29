package main

import (
	"context"
	"github.com/10wvw01/business/business"
	rt "github.com/10wvw01/node-scheduler/pkg/runtime"
	"log"
	"os/signal"
	"syscall"
)

func main() {
	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	defer cancel()
	a := business.NewActor(cancel)
	if e := rt.Run(ctx, a); e != nil {
		log.Fatal(e)
	}
	if e := a.Error(); e != nil { log.Fatal(e) }
}
