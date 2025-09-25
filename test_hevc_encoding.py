#!/usr/bin/env python3
"""
Simple HEVC encoding test script
Tests different encoders and settings without LoRa transmission
"""

import cv2
import subprocess
import tempfile
import os
import sys

def test_encoder(encoder, input_path, output_path, crf=28, preset='fast'):
    """Test a specific HEVC encoder"""
    print(f"\nTesting encoder: {encoder}")
    
    if encoder == 'hevc_videotoolbox':
        # VideoToolbox encoder uses bitrate instead of CRF
        bitrate = max(100, 2000 - crf * 50)
        cmd = [
            'ffmpeg', '-y',
            '-i', input_path,
            '-c:v', 'hevc_videotoolbox',
            '-b:v', f'{bitrate}k',
            '-allow_sw', '1',
            '-f', 'hevc',
            output_path
        ]
    elif encoder == 'libx265':
        cmd = [
            'ffmpeg', '-y',
            '-i', input_path,
            '-c:v', 'libx265',
            '-crf', str(crf),
            '-preset', preset,
            '-x265-params', 'log-level=error',
            '-f', 'hevc',
            output_path
        ]
    else:
        print(f"Unknown encoder: {encoder}")
        return False
    
    print(f"Command: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        
        if result.returncode == 0 and os.path.exists(output_path):
            file_size = os.path.getsize(output_path)
            print(f"✅ Success! Output size: {file_size} bytes")
            return True
        else:
            print(f"❌ Failed with return code: {result.returncode}")
            if result.stderr:
                stderr = result.stderr.decode()
                print(f"Error output:\n{stderr}")
            return False
            
    except subprocess.TimeoutExpired:
        print("❌ Timeout!")
        return False
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False

def main():
    print("HEVC Encoding Test")
    print("==================")
    
    # Check FFmpeg
    try:
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=5)
        if result.returncode != 0:
            print("❌ FFmpeg not found!")
            sys.exit(1)
        print("✅ FFmpeg found")
    except:
        print("❌ FFmpeg not available!")
        sys.exit(1)
    
    # Check available encoders
    try:
        result = subprocess.run(['ffmpeg', '-encoders'], capture_output=True, timeout=5)
        encoders_output = result.stdout.decode()
        
        available_encoders = []
        if 'hevc_videotoolbox' in encoders_output:
            available_encoders.append('hevc_videotoolbox')
        if 'libx265' in encoders_output:
            available_encoders.append('libx265')
        
        print(f"Available HEVC encoders: {available_encoders}")
        
        if not available_encoders:
            print("❌ No HEVC encoders found!")
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ Error checking encoders: {e}")
        sys.exit(1)
    
    # Capture a test frame
    print("\nCapturing test frame...")
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("❌ Could not open camera!")
        sys.exit(1)
    
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 320)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 240)
    
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        print("❌ Could not capture frame!")
        sys.exit(1)
    
    print(f"✅ Captured frame: {frame.shape}")
    
    # Save test frame
    temp_dir = tempfile.mkdtemp(prefix='hevc_test_')
    input_path = os.path.join(temp_dir, 'test_frame.png')
    cv2.imwrite(input_path, frame)
    
    print(f"Test frame saved to: {input_path}")
    
    # Test each encoder
    results = {}
    for encoder in available_encoders:
        output_path = os.path.join(temp_dir, f'test_output_{encoder}.hevc')
        success = test_encoder(encoder, input_path, output_path)
        results[encoder] = success
        
        if success and os.path.exists(output_path):
            # Try to decode it back to verify
            decode_path = os.path.join(temp_dir, f'decoded_{encoder}.png')
            decode_cmd = [
                'ffmpeg', '-y',
                '-f', 'hevc',
                '-i', output_path,
                '-f', 'image2',
                '-vframes', '1',
                decode_path
            ]
            
            try:
                decode_result = subprocess.run(decode_cmd, capture_output=True, timeout=5)
                if decode_result.returncode == 0 and os.path.exists(decode_path):
                    print(f"✅ Decode test passed for {encoder}")
                else:
                    print(f"⚠️  Decode test failed for {encoder}")
            except:
                print(f"⚠️  Could not test decode for {encoder}")
    
    # Summary
    print(f"\n{'='*50}")
    print("SUMMARY")
    print(f"{'='*50}")
    
    working_encoders = [enc for enc, success in results.items() if success]
    
    if working_encoders:
        print(f"✅ Working encoders: {working_encoders}")
        print(f"\nRecommended command line options:")
        
        if 'libx265' in working_encoders:
            print(f"  For libx265: --encoder libx265")
        if 'hevc_videotoolbox' in working_encoders:
            print(f"  For VideoToolbox: --encoder hevc_videotoolbox")
            
        print(f"\nTest encoding without serial:")
        print(f"  python3 video_transmitter.py --test-encoding --encoder {working_encoders[0]}")
        
    else:
        print("❌ No working encoders found!")
        print("\nTroubleshooting:")
        print("1. Make sure FFmpeg is installed with HEVC support")
        print("2. On macOS: brew install ffmpeg")
        print("3. Try using libx265 instead of VideoToolbox")
    
    # Clean up
    try:
        for file in os.listdir(temp_dir):
            os.remove(os.path.join(temp_dir, file))
        os.rmdir(temp_dir)
    except:
        pass

if __name__ == "__main__":
    main()
