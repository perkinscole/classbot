# Wiring

A plan, not a record: nothing here has been built or tested on the robot. The sensors are listed in SPEC
section 12.1.

## Power

![Power](wiring-power.svg)

The stop button holds the relay closed, so pressing it, or a broken wire to it, cuts power to the motors only.
The software then sees the motor controller disappear and latches its own stop (D5).

## Motors

![Motors](wiring-motors.svg)

Wire colors are from Pololu. TODO: measure on robot: which way each motor turns (`invert_left`, `invert_right`).

## Cables from the Jetson

![Cables from the Jetson](wiring-cables.svg)

The two lidars, the motor controller and the screen fill the four USB-A ports, so the light strip has its own
5 V converter. TODO: measure on robot: the serial port names of the motor controller and both lidars.

## Sensors

![Sensors](wiring-sensors.svg)

3.3 V only. TODO: measure on robot: the 3.3 V current, and whether the 1 m run needs a slower I2C clock.

## Wire list

| Group | From | To | Wire or note |
| --- | --- | --- | --- |
| Power | Battery + (XT60) | Fuse F1, 15 A | 14 AWG red |
| Power | Fuse F1 | Switch | 14 AWG red |
| Power | Switch | Relay 30 | 14 AWG red |
| Power | Relay 87 | RoboClaw main battery + | 14 AWG red |
| Power | Battery − | RoboClaw main battery − | 14 AWG black |
| Power | Switch | Fuse F2, 5 A | 18 AWG red |
| Power | Fuse F2 | Jetson plug, center | 18 AWG red |
| Power | Battery − | Jetson plug, outside | 18 AWG black |
| Power | Fuse F2 | 5 V converter, 12 V in + | 18 AWG red |
| Power | Battery − | 5 V converter, 12 V in − | 18 AWG black |
| Power | 5 V converter, USB socket | Light strip | its own USB plug |
| Stop circuit | Fuse F2 | Stop button, one NC screw | 18 AWG red |
| Stop circuit | Stop button, other NC screw | Relay 86 | 18 AWG red |
| Stop circuit | Relay 85 | Battery − | 18 AWG black |
| Protection | R1, 1 kΩ | Across relay 30 and 87 | either way round |
| Protection | D1, band end | Between F1 and the switch | 18 AWG or thicker |
| Protection | D1, other end | RoboClaw main battery + | 18 AWG or thicker |
| Protection | D2, 1N4007 | Relay 86 and 85 | band on 86 |
| Motors | Left motor red | M1A | motor lead |
| Motors | Left motor black | M1B | motor lead |
| Motors | Left encoder blue | EN1 +5 V | jumper |
| Motors | Left encoder green | EN1 − | jumper |
| Motors | Left encoder yellow | EN1 A | jumper |
| Motors | Left encoder white | EN1 B | jumper |
| Motors | Right motor red | M2A | motor lead |
| Motors | Right motor black | M2B | motor lead |
| Motors | Right encoder blue | EN2 +5 V | jumper |
| Motors | Right encoder green | EN2 − | jumper |
| Motors | Right encoder yellow | EN2 A | jumper |
| Motors | Right encoder white | EN2 B | jumper |
| Cables | Jetson USB-A 1 | Lower lidar | Its own USB cable, about 1.5 m |
| Cables | Jetson USB-A 2 | Motor controller | USB cable, about 1.5 m |
| Cables | Jetson USB-A 3 | Screen, TOUCH socket | USB cable |
| Cables | Jetson USB-A 4 | Upper lidar | Its own USB cable, about 1 m |
| Cables | Jetson USB-C | Speakerphone | Its own cable, without the USB-A adapter |
| Cables | Jetson DisplayPort | Screen, HDMI socket | DisplayPort to HDMI adapter, then HDMI cable |
| Cables | Jetson CAM0 | Camera | 22-pin to 15-pin ribbon, contacts face the board |
| Sensors | Jetson pin 3 | Multiplexer SDA | data |
| Sensors | Jetson pin 5 | Multiplexer SCL | clock |
| Sensors | Jetson pin 1 | Multiplexer VIN | 3.3 V |
| Sensors | Jetson pin 6 | Multiplexer GND | ground |
| Sensors | Multiplexer A0, A1, A2 | Multiplexer GND | address 0x70 |
| Sensors | Multiplexer RST | Multiplexer VIN | keeps it running |
| Sensors | Front 1 (far left): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Front 2 (left): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Front 3 (right): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Front 4 (far right): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Tilt (BNO055): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Table 1 (left): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Table 2 (right): VIN, GND | 3.3 V and ground | jumpers |
| Sensors | Front 1 (far left): SDA, SCL | Multiplexer SD0, SC0 | jumpers |
| Sensors | Front 2 (left): SDA, SCL | Multiplexer SD1, SC1 | jumpers |
| Sensors | Front 3 (right): SDA, SCL | Multiplexer SD2, SC2 | jumpers |
| Sensors | Front 4 (far right): SDA, SCL | Multiplexer SD3, SC3 | jumpers |
| Sensors | Tilt (BNO055): SDA, SCL | Multiplexer SD4, SC4 | jumpers |
| Sensors | Table 1 (left): SDA, SCL | Multiplexer SD5, SC5 | jumpers |
| Sensors | Table 2 (right): SDA, SCL | Multiplexer SD6, SC6 | jumpers |

## First power-on

1. Battery unplugged, wheels off the ground. Set the multimeter to beep and check that no red wire connects to a black one.
2. Pull the plugs from the Jetson and RoboClaw. Press the stop button, plug in the battery and turn the switch on.
3. Measure the Jetson plug. It should read 11 to 12.6 V, with + on the center.
4. Measure the RoboClaw wires with the stop button released. They should read the same, with + on the red one. Press the button and listen for the relay to click off. The meter can still show voltage through R1, which is too weak to turn a motor.
5. Turn off, unplug the battery, and connect the Jetson and RoboClaw.
6. Every start after that: stop button down, switch on, wait 5 seconds, then release the button. R1 fills the RoboClaw gently in that time.
7. First motor test at low speed, wheels still off the ground. If a wheel speeds up by itself, press the stop button and swap the yellow and white wires on that motor.
8. With the wheels turning slowly, press the stop button. Both wheels must stop and the Jetson must stay on. Do not put the robot on the floor until this works.
