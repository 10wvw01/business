#!/bin/bash
set -eu
sudo k3s ctr images import build/yunhe-v21.tar
sudo install -d -o 15000 -g 15000 -m 0750 /run/yunhe-v21/node{1,2,3}/runtime
sudo chown 15000:15000 /run/yunhe-v21/node{1,2,3}
sudo install -d /srv/yunhe-v21/so
sudo install -m0444 build/*.so /srv/yunhe-v21/so/
sha256sum /srv/yunhe-v21/so/*.so
