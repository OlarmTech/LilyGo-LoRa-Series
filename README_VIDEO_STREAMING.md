# LoRa Serial Bridge HEVC Video Streaming

This system demonstrates live video streaming over LoRa using HEVC (H.265) compression for maximum efficiency. The setup can stream live video from a MacBook camera through the LoRa serial bridge with impressive compression ratios.

## 🎥 Overview

The HEVC video streaming system consists of:
1. **Arduino Transmitter**: Modified `Transmit_Interrupt.ino` with FLRC mode for maximum throughput
2. **Arduino Receiver**: Modified `Receive_Interrupt.ino` for real-time data reception
3. **Python Video Transmitter**: `video_transmitter.py` - Captures, encodes with HEVC, and streams
4. **Python Video Receiver**: `video_receiver.py` - Receives, decodes, and displays video in real-time

## 🚀 Key Features

### HEVC Compression Benefits
- **Superior Compression**: 50-70% better compression than H.264
- **Hardware Acceleration**: Uses VideoToolbox on macOS for efficient encoding/decoding
- **Low Latency**: Frame-by-frame encoding for minimal delay
- **Quality Control**: Configurable CRF (Constant Rate Factor) for quality vs. size trade-off

### Real-time Performance
- **Adaptive Frame Rate**: Automatically adjusts to LoRa link capacity
- **Frame Buffering**: Intelligent queuing to handle network variations
- **Live Display**: Real-time video playback with frame rate monitoring
- **Statistics**: Detailed performance metrics and throughput monitoring

## 📋 Setup Requirements

### 1. Install FFmpeg with HEVC Support

**macOS:**
```bash
brew install ffmpeg
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install ffmpeg
```

**Verify HEVC support:**
```bash
ffmpeg -encoders | grep hevc
ffmpeg -decoders | grep hevc
```

### 2. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 3. Hardware Setup

1. Flash the modified Arduino code to both devices
2. Connect devices via USB
3. Note the serial port names
4. Ensure good LoRa signal quality between devices

## 🎬 Usage

### Video Transmitter

**Basic streaming (320x240 @ 5 FPS):**
```bash
python3 video_transmitter.py --port /dev/tty.usbserial-0001
```

**High quality streaming:**
```bash
python3 video_transmitter.py --port /dev/tty.usbserial-0001 \
    --width 640 --height 480 --fps 3 --crf 23 --preset medium
```

**Low bandwidth streaming:**
```bash
python3 video_transmitter.py --port /dev/tty.usbserial-0001 \
    --width 160 --height 120 --fps 2 --crf 35 --preset fast
```

**Transmitter Options:**
- `--port, -p`: Serial port (required)
- `--baud, -b`: Baud rate (default: 115200)
- `--camera, -c`: Camera index (default: 0)
- `--fps, -f`: Target frames per second (1-30, default: 5)
- `--width, -w`: Frame width (default: 320)
- `--height, -h`: Frame height (default: 240)
- `--encoder, -e`: HEVC encoder (auto, hevc_videotoolbox, libx265)
- `--crf`: Quality 0-51, lower=better (default: 28)
- `--preset`: Speed preset (ultrafast, fast, medium, slow)

### Video Receiver

**Basic reception with GUI:**
```bash
python3 video_receiver.py --port /dev/tty.usbserial-0002
```

**Save frames to disk:**
```bash
python3 video_receiver.py --port /dev/tty.usbserial-0002 --save
```

**Console-only mode:**
```bash
python3 video_receiver.py --port /dev/tty.usbserial-0002 --no-gui --save
```

**Receiver Options:**
- `--port, -p`: Serial port (required)
- `--baud, -b`: Baud rate (default: 115200)
- `--save, -s`: Save received frames to disk
- `--save-dir, -d`: Directory to save frames
- `--no-gui`: Run without GUI (console only)

## 📡 Video Streaming Protocol

### Frame Transmission Protocol

1. **Frame Header**: `FRAME_START:<frame_number>:<size>\n`
   - Indicates start of new frame
   - Contains frame sequence number and size in bytes

2. **Frame Data**: Raw HEVC encoded frame data
   - Sent in 120-byte chunks through LoRa bridge
   - Each chunk wrapped with "TFLRC" identifier

3. **Frame Footer**: `FRAME_END:<frame_number>\n`
   - Indicates end of frame transmission
   - Used for synchronization and error detection

### HEVC Encoding Pipeline

```
Camera → OpenCV → FFmpeg HEVC Encoder → Serial Chunks → LoRa Bridge
```

### HEVC Decoding Pipeline

```
LoRa Bridge → Serial Assembly → FFmpeg HEVC Decoder → OpenCV → GUI Display
```

## ⚡ Performance Optimization

### Encoder Settings for Different Scenarios

**Maximum Quality (slow):**
- CRF: 18-23
- Preset: slow
- Resolution: 640x480
- FPS: 1-2

**Balanced (recommended):**
- CRF: 28-32
- Preset: fast
- Resolution: 320x240
- FPS: 3-5

**Maximum Speed (low quality):**
- CRF: 35-40
- Preset: ultrafast
- Resolution: 160x120
- FPS: 5-10

### Hardware Acceleration

**macOS VideoToolbox:**
- Automatic hardware acceleration
- Lower CPU usage
- Faster encoding/decoding
- Better battery life

**Software Encoding (libx265):**
- Better compression efficiency
- More configuration options
- Higher CPU usage
- Cross-platform compatibility

## 📊 Expected Performance

### Typical Frame Sizes (HEVC)
- **160x120**: 500-2000 bytes per frame
- **320x240**: 1000-5000 bytes per frame
- **640x480**: 3000-15000 bytes per frame

### Transmission Times (over LoRa)
- **Small frame (1KB)**: 3-5 seconds
- **Medium frame (3KB)**: 8-12 seconds
- **Large frame (10KB)**: 25-35 seconds

### Realistic Streaming Rates
- **160x120 @ 5 FPS**: ~1 frame every 5-8 seconds
- **320x240 @ 3 FPS**: ~1 frame every 10-15 seconds
- **640x480 @ 1 FPS**: ~1 frame every 30-45 seconds

## 🛠️ Troubleshooting

### Common Issues

**FFmpeg not found:**
```bash
# Install FFmpeg
brew install ffmpeg  # macOS
sudo apt install ffmpeg  # Linux
```

**HEVC encoder not available:**
```bash
# Check available encoders
ffmpeg -encoders | grep hevc
```

**Poor video quality:**
- Lower CRF value (better quality, larger files)
- Use slower preset (better compression)
- Increase resolution if bandwidth allows

**Slow transmission:**
- Increase CRF value (lower quality, smaller files)
- Reduce resolution
- Use faster preset
- Lower frame rate

**Frame drops/stuttering:**
- Check LoRa signal quality
- Reduce frame rate
- Increase chunk delays in transmitter
- Monitor queue sizes

### Debug Information

Both scripts provide comprehensive logging:
- Frame capture and encoding status
- Transmission progress and timing
- Reception and decoding status
- Real-time performance statistics
- Error messages and recovery attempts

## 🎯 Example Session

**Terminal 1 (Transmitter):**
```bash
$ python3 video_transmitter.py --port /dev/tty.usbserial-0001 --fps 3 --crf 30
Connected to /dev/tty.usbserial-0001 at 115200 baud
FFmpeg with HEVC support detected
Using VideoToolbox hardware HEVC encoder
Camera initialized: 320x240 @ 3 FPS
Starting HEVC encoder: hevc_videotoolbox, CRF=30, preset=fast
Starting video stream: 320x240 @ 3 FPS
Press Ctrl+C to stop streaming

Sent frame 1: 2847 bytes
Sent frame 2: 1923 bytes
Sent frame 3: 2156 bytes

--- Video Transmission Stats ---
Runtime: 45.2 seconds
Frames captured: 12 (0.3 FPS)
Frames encoded: 12
Frames sent: 12 (0.3 FPS)
Bytes sent: 28456 (629.4 B/s)
Queue size: 0
```

**Terminal 2 (Receiver):**
```bash
$ python3 video_receiver.py --port /dev/tty.usbserial-0002
Connected to /dev/tty.usbserial-0002 at 115200 baud
FFmpeg with HEVC support detected
Starting video receive loop...
Starting video display window...

Receiving frame 1: 2847 bytes
Received frame 1: 2847 bytes in 8.2s
Receiving frame 2: 1923 bytes
Received frame 2: 1923 bytes in 5.8s

--- Video Reception Stats ---
Runtime: 45.8 seconds
Frames received: 12 (0.3 FPS)
Frames decoded: 12 (0.3 FPS)
Frames displayed: 12 (0.3 FPS)
Bytes received: 28456 (621.2 B/s)
Queue size: 0
```

## 🌟 Advanced Features

### Frame Rate Adaptation
The system automatically adapts to available bandwidth:
- Monitors transmission times
- Adjusts frame rate dynamically
- Maintains quality while preventing buffer overflow

### Error Recovery
- Timeout handling for incomplete frames
- Automatic retry on encoding/decoding failures
- Graceful degradation on poor signal quality

### Statistics and Monitoring
- Real-time FPS monitoring
- Bandwidth utilization tracking
- Frame size analysis
- Queue depth monitoring

This HEVC video streaming system showcases the impressive capabilities of your LoRa serial bridge, demonstrating that even low-bandwidth wireless links can carry meaningful video content with proper compression! 🚀📹
