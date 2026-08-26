#!/bin/bash

set -e

echo "Waiting for MongoDB..."

until mongosh \
    --host mongodb-container:27017 \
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
    --host mongodb-container:27017 \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --quiet \
    --eval "
        try {
            rs.status();
            print('INITIALIZED');
        } catch (e) {
            if (e.codeName === 'NotYetInitialized') {
                print('NOT_INITIALIZED');
            } else {
                throw e;
            }
        }
    ")

if echo "$RS_STATUS" | grep -q "INITIALIZED"; then
    echo "Replica Set already initialized."
    exit 0
fi

echo "Initializing Replica Set..."

mongosh \
    --host mongodb-container:27017 \
    -u "$MONGO_INITDB_ROOT_USERNAME" \
    -p "$MONGO_INITDB_ROOT_PASSWORD" \
    --authenticationDatabase admin \
    --eval '
        rs.initiate({
            _id: "rs0",
            members: [
                {
                    _id: 0,
                    host: "mongodb-container:27017"
                }
            ]
        })
    '

echo "Replica Set initialization completed."

echo "Waiting for PRIMARY..."

until mongosh \
    --host mongodb-container:27017 \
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