package integration

import (
	_ "github.com/10wvw01/data-pool/pkg/datapool"
	a "github.com/10wvw01/node-scheduler/pkg/taskapi"
	"os"
	"os/exec"
	"plugin"
	"runtime/debug"
	"testing"
)

func TestBuiltPlugin(t *testing.T) {
	path := os.Getenv("CHECK_SO")
	if path == "" {
		path = t.TempDir() + "/task.so"
		args := []string{"build", "-buildmode=plugin", "-o", path}
		bi, _ := debug.ReadBuildInfo()
		for _, v := range bi.Settings {
			if v.Key == "-race" && v.Value == "true" {
				args = append(args, "-race")
			}
		}
		if out, e := exec.Command("go", append(args, "../../example/plugin")...).CombinedOutput(); e != nil {
			t.Fatal(e, string(out))
		}
	}
	p, err := plugin.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	task, e := p.Lookup("TaskA")
	if e != nil {
		t.Fatal(e)
	}
	builder, e := p.Lookup("NewResultNotify")
	if e != nil {
		t.Fatal(e)
	}
	if _, ok := task.(a.FuncHandler); !ok {
		t.Fatal("TaskA ABI")
	}
	if _, ok := builder.(a.MessageBuilder); !ok {
		t.Fatal("builder ABI")
	}
}
