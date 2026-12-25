package business

type SessionDataA struct {
	SessionID string
	Payload   []byte
}
type ResultDataB struct {
	SessionID string
	Result    []byte
}
type ResultNotify struct {
	SessionID string
	Code      int
}
