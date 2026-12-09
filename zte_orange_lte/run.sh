#!/usr/bin/with-contenv bashio
# Options are read by app.py from /data/options.json; here only the MQTT broker.
set -e
export TZ="${TZ:-Europe/Warsaw}"

if bashio::config.true 'mqtt_override.enabled'; then
    bashio::log.info "Using the manually configured MQTT broker"
    export MQTT_HOST="$(bashio::config 'mqtt_override.host')"
    export MQTT_PORT="$(bashio::config 'mqtt_override.port')"
    export MQTT_USER="$(bashio::config 'mqtt_override.user' '')"
    export MQTT_PASSWORD="$(bashio::config 'mqtt_override.password' '')"
elif bashio::services.available 'mqtt'; then
    export MQTT_HOST="$(bashio::services 'mqtt' 'host')"
    export MQTT_PORT="$(bashio::services 'mqtt' 'port')"
    export MQTT_USER="$(bashio::services 'mqtt' 'username')"
    export MQTT_PASSWORD="$(bashio::services 'mqtt' 'password')"
else
    bashio::exit.nok "No MQTT broker: install the 'Mosquitto broker' add-on or enable mqtt_override."
fi

exec python3 -u /app/app.py
