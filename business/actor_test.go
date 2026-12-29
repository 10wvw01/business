package business

import (
	"testing"
)

func TestDecodeInput(t *testing.T) {
	for _, s := range []string{`{}`, `{"object_type":"A","data":null}`, `{"object_type":"A","data":[]}`, `{"object_type":"","data":{}}`} {
		if _, err := decodeInput([]byte(s)); err == nil { t.Fatalf("accepted %s",s) }
	}
	input, err := decodeInput([]byte(`{"object_type":"SessionDataA","data":{"SessionID":"one","Payload":"cGhlcm9tb25l"}}`))
	if err != nil || input.ObjectType != "SessionDataA" { t.Fatal(input,err) }
}
