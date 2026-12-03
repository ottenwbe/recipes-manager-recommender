#!/bin/bash

MAINTAINER="Beate Ottenwaelder <ottenwbe.public@gmail.com>"
DATE=$(date +"%F %T")
IS_PROD=$3
BUILDX_PARAM=$4

if [ "prod" == "${IS_PROD}" ]; then
    APP_VERSION=$(git describe --tags --always --match=v* 2> /dev/null || echo v0.0.0)
else
    APP_VERSION="development"
fi

echo "Application in Version = ${APP_VERSION}"

# Registry password is taken from the DOCKER_PASSWORD environment variable so
# it never appears in the process list (argv) or shell history.
if [ -z "${DOCKER_PASSWORD}" ]; then
    echo "Error: set DOCKER_PASSWORD in the environment before running this script." >&2
    exit 1
fi
printf '%s' "${DOCKER_PASSWORD}" | docker login -u "$1" --password-stdin
docker buildx build ${BUILDX_PARAM} --platform linux/amd64 --label "version=${APP_VERSION}" --label "build_date=${DATE}"  --label "maintaner=${MAINTAINER}" -t "ottenwbe/recipes-manager-recommender:${APP_VERSION}" -f Dockerfile .
