# Wheel Manipulation Project

## Overview
This project demonstrates how a man-in-the-middle proxy can manipulate the outcome of a wheel spinning application within a controlled network environment.

## Components

- **mitm-proxy/mitm.py**: Intercepts traffic and injects JavaScript to override RNG.
- **mitm-proxy/controller.py**: WebSocket server for control panel communication.
- **control-panel/index.html**: UI for selecting wheel outcome.
- **run_wheel_system.py**: Unified launcher for Ubuntu/Linux.

## Setup Instructions (Linux/Ubuntu)

### Prerequisites
- Ubuntu Desktop (22.04 LTS recommended)
- Python 3.8+
- mitmproxy (`sudo apt install mitmproxy`)
- Administrative/root privileges

### Installation
1. Clone or copy this repository to your Ubuntu system.
2. Install mitmproxy:
   ```bash
   sudo apt update
   sudo apt install mitmproxy
   ```
3. Enable IP forwarding:
   ```bash
   echo 1 | sudo tee /proc/sys/net/ipv4/ip_forward
   ```
4. Set up ARP spoofing and iptables (see main instructions above).
5. Run the system:
   ```bash
   python3 run_wheel_system.py
   ```

### Target Device Configuration
- Install mitmproxy CA certificate on the target device (`~/.mitmproxy/mitmproxy-ca-cert.pem`).
- Connect the target device to the same WiFi network.

### Usage
- Open the control panel: `http://localhost:8000/`
- Enter the desired wheel outcome and activate before the target spins.

### Cleanup
- Stop all services with Ctrl+C in the terminal.

## Disclaimer
For educational use only. Do not use without authorization.

## Troubleshooting
- Ensure all devices are on the same network.
- Certificate errors: verify CA is installed on the target device.
- Proxy bypass: some apps may not use system proxy settings.