#!/usr/bin/env bash
# =============================================================================
# deploy.sh  –  AIClient2API Ubuntu deployment script
# Run as root on the target Ubuntu VM:
#   bash deploy.sh
# =============================================================================
set -euo pipefail

APP_DIR="/opt/aiclient2api"
APP_USER="aiclient"
SERVICE="aiclient2api"
NODE_REQUIRED="20"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }

# ── 1. Root check ─────────────────────────────────────────────────────────────
[[ $EUID -eq 0 ]] || error "Run as root: sudo bash deploy.sh"

# ── 2. Node.js ────────────────────────────────────────────────────────────────
info "Checking Node.js..."
if ! command -v node &>/dev/null || [[ $(node -e "process.exit(parseInt(process.version.slice(1))<${NODE_REQUIRED}?1:0)" 2>&1; echo $?) -eq 1 ]]; then
    info "Installing Node.js ${NODE_REQUIRED} via NodeSource..."
    curl -fsSL https://deb.nodesource.com/setup_${NODE_REQUIRED}.x | bash -
    apt-get install -y nodejs
fi
NODE_VER=$(node --version)
info "Node.js: $NODE_VER"

# ── 3. System packages ────────────────────────────────────────────────────────
info "Installing system packages..."
apt-get update -qq
apt-get install -y curl git ufw

# ── 4. App user ───────────────────────────────────────────────────────────────
if ! id "$APP_USER" &>/dev/null; then
    useradd --system --shell /bin/bash --home-dir "$APP_DIR" --create-home "$APP_USER"
    info "Created user: $APP_USER"
fi

# ── 5. Copy files ─────────────────────────────────────────────────────────────
info "Deploying app to $APP_DIR..."
# If running from the project root (scp'd), copy current directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

if [[ -f "$PROJECT_ROOT/package.json" ]]; then
    rsync -a --delete \
        --exclude='.git' \
        --exclude='node_modules' \
        --exclude='logs' \
        --exclude='deploy/*.sh' \
        "$PROJECT_ROOT/" "$APP_DIR/"
    info "Files copied from $PROJECT_ROOT"
else
    warn "Run this script from the project's deploy/ directory after uploading the project."
fi

# ── 6. Fix Windows paths ──────────────────────────────────────────────────────
info "Fixing Windows-style paths in config files..."
node "$APP_DIR/deploy/fix-paths.js"

# ── 7. npm install ────────────────────────────────────────────────────────────
info "Installing npm dependencies..."
cd "$APP_DIR"
npm install --omit=dev

# ── 8. Permissions ────────────────────────────────────────────────────────────
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
chmod -R 750 "$APP_DIR"
chmod 640 "$APP_DIR/configs"/*.json 2>/dev/null || true

# ── 9. Systemd service ────────────────────────────────────────────────────────
info "Installing systemd service..."
cp "$APP_DIR/deploy/aiclient2api.service" "/etc/systemd/system/${SERVICE}.service"
systemctl daemon-reload
systemctl enable "$SERVICE"
systemctl restart "$SERVICE"

sleep 3
if systemctl is-active --quiet "$SERVICE"; then
    info "Service is running!"
else
    error "Service failed to start. Check: journalctl -u $SERVICE -n 50"
fi

# ── 10. Firewall ──────────────────────────────────────────────────────────────
info "Configuring UFW firewall..."
ufw allow ssh
ufw allow 3000/tcp comment 'AIClient2API Web UI + API'
ufw allow 3100/tcp comment 'AIClient2API Master Manager'
ufw --force enable

info "Firewall rules applied."

# ── Done ──────────────────────────────────────────────────────────────────────
PUBLIC_IP=$(curl -s ifconfig.me 2>/dev/null || echo "<server-ip>")
echo ""
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo -e "${GREEN}  AIClient2API deployed successfully!${NC}"
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo ""
echo "  Web UI:    http://${PUBLIC_IP}:3000"
echo "  Master:    http://${PUBLIC_IP}:3100/master/status"
echo "  Password:  admin123  (change in configs/pwd)"
echo ""
echo "  Useful commands:"
echo "    systemctl status $SERVICE"
echo "    journalctl -u $SERVICE -f"
echo "    systemctl restart $SERVICE"
echo ""
