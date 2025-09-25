# LoRa Serial Bridge Image Test

This directory contains Python scripts to test the LoRa serial bridge by transmitting camera images from a MacBook to a receiver that displays them in a popup window.

## Overview

The system consists of:
1. **Arduino Transmitter**: Modified `Transmit_Interrupt.ino` that reads serial data and transmits it via LoRa/FLRC
2. **Arduino Receiver**: Modified `Receive_Interrupt.ino` that receives LoRa data and outputs it to serial
3. **Python Transmitter Script**: `transmitter_test.py` - Captures camera images and sends them in 124-byte chunks
4. **Python Receiver Script**: `receiver_test.py` - Receives image data and displays it in a popup window

## Setup

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 2. Hardware Setup

1. Flash the modified `Transmit_Interrupt.ino` to your transmitter device
2. Flash the modified `Receive_Interrupt.ino` to your receiver device
3. Connect both devices via USB to your computer(s)
4. Note the serial port names (e.g., `/dev/tty.usbserial-0001`)

### 3. Find Serial Ports

On macOS, list available serial ports:
```bash
ls /dev/tty.usb*
```

## Usage

### Transmitter Side

Run the transmitter script to capture and send images:

```bash
# Basic usage - send one image
python3 transmitter_test.py --port /dev/tty.usbserial-0001

# Send multiple images with custom settings
python3 transmitter_test.py --port /dev/tty.usbserial-0001 --count 5 --interval 10 --quality 70

# Continuous transmission
python3 transmitter_test.py --port /dev/tty.usbserial-0001 --count 0 --interval 5
```

**Transmitter Options:**
- `--port, -p`: Serial port (required)
- `--baud, -b`: Baud rate (default: 115200)
- `--camera, -c`: Camera index (default: 0 for built-in camera)
- `--quality, -q`: JPEG quality 1-100 (default: 50)
- `--interval, -i`: Interval between images in seconds (default: 5.0)
- `--count, -n`: Number of images to send (default: 1, 0 for continuous)

### Receiver Side

Run the receiver script to receive and display images:

```bash
# Basic usage with GUI
python3 receiver_test.py --port /dev/tty.usbserial-0002

# Save images to disk and display in GUI
python3 receiver_test.py --port /dev/tty.usbserial-0002 --save

# Console only mode (no GUI)
python3 receiver_test.py --port /dev/tty.usbserial-0002 --no-gui --save
```

**Receiver Options:**
- `--port, -p`: Serial port (required)
- `--baud, -b`: Baud rate (default: 115200)
- `--save, -s`: Save received images to disk
- `--save-dir, -d`: Directory to save images (default: received_images)
- `--no-gui`: Run without GUI (console only)

## Protocol Details

### Image Transmission Protocol

1. **Header**: `IMG_START:<size>\\n` - Indicates start of image with size in bytes
2. **Data**: Raw JPEG image data sent in 124-byte chunks
3. **Footer**: `IMG_END\\n` - Indicates end of image transmission

### LoRa Packet Format

Each LoRa packet contains:
- 5 bytes: Identifier `TFLRC`
- Up to 250 bytes: Payload data (limited by FLRC mode)

The Python transmitter sends 124-byte chunks to ensure they fit within the LoRa payload limits with room for protocol overhead.

## Troubleshooting

### Common Issues

1. **Camera not found**: Make sure no other applications are using the camera
2. **Serial port not found**: Check the port name and permissions
3. **Transmission timeout**: Reduce image quality or check LoRa link quality
4. **GUI not working**: Install tkinter or use `--no-gui` mode

### Performance Tips

1. **Reduce image quality** (--quality 30-50) for faster transmission
2. **Check LoRa signal strength** - closer devices = better performance  
3. **Increase interval** between images to prevent buffer overflow
4. **Monitor serial buffer** - the Arduino has limited memory

### Debug Information

Both scripts provide detailed console output including:
- Image capture status
- Transmission progress
- Chunk-by-chunk progress
- Error messages
- Transfer rates

## Example Session

**Terminal 1 (Transmitter):**
```bash
$ python3 transmitter_test.py --port /dev/tty.usbserial-0001 --quality 40
Connected to /dev/tty.usbserial-0001 at 115200 baud
Capturing image...
Image captured: 15234 bytes
Sending header: IMG_START:15234
Sending 15234 bytes in 123 chunks of 124 bytes
Sending chunk 1/123 (124 bytes)
Sending chunk 2/123 (124 bytes)
...
Sending footer: IMG_END
Image transmission complete!
```

**Terminal 2 (Receiver):**
```bash
$ python3 receiver_test.py --port /dev/tty.usbserial-0002 --save
Connected to /dev/tty.usbserial-0002 at 115200 baud
Starting receive loop...
Starting image display window...
Waiting for image header...
Received: IMG_START:15234
Expecting image of 15234 bytes
Receiving image data...
Progress: 3472/15234 bytes (22.8%) - 347.2 B/s
Progress: 7688/15234 bytes (50.5%) - 384.4 B/s
...
Received 15234 bytes in 42.3 seconds (360.1 B/s)
Image saved as received_images/received_image_20231025_143022.jpg
Image added to display queue
Displayed image #1
```

## Performance Expectations

With FLRC mode on SX1280:
- **Theoretical max**: ~1.3 Mbps
- **Practical throughput**: ~300-500 bytes/second for images
- **Typical image**: 15-30 KB (30-90 seconds transmission time)
- **Chunk size**: 124 bytes (fits in 250-byte LoRa payload with overhead)

The relatively slow speed is due to:
- LoRa protocol overhead
- Serial communication delays
- Arduino processing time
- Error handling and retransmission
