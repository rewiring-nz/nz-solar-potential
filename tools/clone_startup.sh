#!/bin/bash
# Boot script of a clone of the build VM (tools/vm_start.sh --clone). Runs as
# root. It takes the job script from the instance's metadata and runs it as
# j, in j's checkout, so the job finds the venv and the .env the image holds
# (the LINZ key: a job run as root, or outside ~/solar-map, has no key).
MD=http://metadata.google.internal/computeMetadata/v1/instance
curl -sf -H "Metadata-Flavor: Google" "$MD/attributes/clone-job" -o /home/j/clone_job.sh || exit 1
chown j:j /home/j/clone_job.sh; chmod +x /home/j/clone_job.sh
su - j -c 'cd ~/solar-map && ~/clone_job.sh' >> /var/log/clone-job.log 2>&1
