#pragma once

#include <DHTesp.h>

#include "sensor_types.h"

class Dht22Sensor {
public:
    void begin();
    Dht22Reading readIfDue(unsigned long nowMs);
    const Dht22Reading& latest() const;

private:
    DHTesp sensor_;
    Dht22Reading latest_;
    unsigned long lastReadMs_ = 0;
};
