.PHONY: build build-all test vet images acceptance-images deploy e2e smoke
build:
	bash scripts/build.sh
build-all:
	bash scripts/build.sh all
test:
	go test -count=1 ./...
	go test -race -count=1 ./...
vet:
	go vet ./...
images: build-all
	python3 scripts/pack-images.py
acceptance-images:
	RUNTIME_TAGS=acceptance bash scripts/build.sh all
	python3 scripts/pack-images.py
deploy:
	bash scripts/deploy.sh
e2e:
	python3 scripts/v21/run.py
	python3 scripts/v21/analyze.py
smoke:
	bash scripts/smoke.sh
