package main

import (
	a "github.com/10wvw01/node-scheduler/pkg/taskapi"
	"testing"
)

func TestBadReference(t *testing.T) {
	var sdk *a.DataSDK
	refs := []*a.ObjRef{{ObjectKey: "demo", Type: "invalid"}}
	if TaskA(a.Task{Objs: refs}, sdk) == nil {
		t.Fatal("task accepted invalid input")
	}
	if msg, err := NewResultNotify(a.Event{Objs: refs}, sdk); err == nil || msg != nil {
		t.Fatal("invalid message")
	}
}
