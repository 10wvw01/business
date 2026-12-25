.PHONY: build build-all test vet deploy e2e smoke
build:
	bash scripts/build.sh
build-all:
	bash scripts/build.sh all
test:
	go test -count=1 ./...
	go test -race -count=1 ./...
vet:
	go vet ./...
deploy: build-all
	python3 scripts/pack-images.py
	bash scripts/deploy.sh
e2e:
	python3 tests/e2e/e2e.py
smoke: build-all
	bash scripts/smoke.sh
