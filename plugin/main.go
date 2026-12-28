package main

import (
	"bytes"
	"errors"
	b "github.com/10wvw01/business/business"
	c "github.com/10wvw01/node-scheduler/common/contract"
	a "github.com/10wvw01/node-scheduler/pkg/taskapi"
	"log"
)

func TaskA(t a.Task, s *a.DataSDK) error {
	if len(t.Objs) != 1 || t.Objs[0] == nil {
		return errors.New("INVALID_REF")
	}
	c.Point("T10", "input=%s", t.Objs[0].ObjectKey)
	var v b.SessionDataA
	if e := s.Get(t.Objs[0], &v); e != nil {
		return e
	}
	c.Point("T11", "session=%s input=%s", v.SessionID, t.Objs[0].ObjectKey)
	if v.SessionID == "" || len(v.Payload) == 0 {
		return errors.New("INVALID_INPUT")
	}
	c.Point("T12", "session=%s", v.SessionID)
	ref, e := s.Put(&b.ResultDataB{SessionID: v.SessionID, Result: bytes.ToUpper(v.Payload)})
	c.Point("T13", "session=%s bucket=%s output=%s", v.SessionID, ref.Bucket, ref.ObjectKey)
	var n *a.NotifyError
	if errors.As(e, &n) {
		log.Printf("notification unconfirmed ref=%s", ref.Bucket+"/"+ref.ObjectKey)
		return nil
	}
	return e
}
func NewResultNotify(ev a.Event, s *a.DataSDK) (any, error) {
	if len(ev.Objs) != 1 || ev.Objs[0] == nil {
		return nil, errors.New("INVALID_REF")
	}
	var v b.ResultDataB
	if e := s.Get(ev.Objs[0], &v); e != nil {
		return nil, e
	}
	if v.SessionID == "" || len(v.Result) == 0 {
		return nil, errors.New("INVALID_RESULT")
	}
	return &b.ResultNotify{SessionID: v.SessionID}, nil
}
