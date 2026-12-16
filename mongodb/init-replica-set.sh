#!/bin/bash

set -e

# Defaults to the main dev-stack hostname for backward compatibility;
# the test stack (docker-compose.test.yml) overrides this to
# mongodb-test-container so both stacks can share this one script
# instead of maintaining two near-identical copies.
MONGO_HOST="${MONGO_HOST:-mongodb-container}:27017"

echo "Waiting for MongoDB..."

until mongosh \
    --host "$MONGO_HOST" \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --eval "db.adminCommand('ping')" \
    > /dev/null 2>&1
do
    sleep 2
done

echo "MongoDB is reachable."

echo "Checking Replica Set..."

RS_STATUS=$(mongosh \
    --host "$MONGO_HOST" \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --quiet \
    --eval "
        try {
            rs.status();
            print('ALREADY_CONFIGURED');
        } catch (e) {
            if (e.codeName === 'NotYetInitialized') {
                print('NEEDS_INIT');
            } else {
                throw e;
            }
        }
    ")

# NOTE: must be a substring that does NOT also appear in the 'needs
# init' marker above -- 'INITIALIZED' used to be checked here, but it's
# a substring of 'NOT_INITIALIZED' too, so `grep -q "INITIALIZED"`
# matched BOTH outcomes and this branch always ran, meaning a genuinely
# fresh replica set was never actually initiated (rs.initiate() below
# was silently skipped) despite logging "already initialized". Confirmed
# by reproducing against a brand-new mongodb_data volume: rs.status()
# kept failing with "no replset config has been received" afterwards.
if echo "$RS_STATUS" | grep -q "ALREADY_CONFIGURED"; then
    echo "Replica Set already initialized."
    exit 0
fi

echo "Initializing Replica Set..."

mongosh \
    --host "$MONGO_HOST" \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --eval "
        rs.initiate({
            _id: \"rs0\",
            members: [
                {
                    _id: 0,
                    host: \"$MONGO_HOST\"
                }
            ]
        })
    "

echo "Replica Set initialization completed."

echo "Waiting for PRIMARY..."

until mongosh \
    --host "$MONGO_HOST" \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --quiet \
    --eval "db.adminCommand('hello').isWritablePrimary" \
    | grep -q true
do
    sleep 2
done

echo "MongoDB PRIMARY is ready."