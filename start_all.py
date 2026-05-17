"""
Life Agent 一键启动
用法: python start_all.py
"""
import subprocess, time, socket, os, sys, traceback

BASE = os.path.dirname(os.path.abspath(__file__))
NAPCAT_DIR = r"D:\AI项目\life-agent\NapCat\NapCat.44498.Shell"
QQ_ACCOUNT = "3856148624"
TARGET_QQ = "2369667868"
CHECK = 30

try:
    NO_WINDOW = subprocess.CREATE_NO_WINDOW
except:
    NO_WINDOW = 0x08000000


def kill_old():
    for name in ["QQ.exe", "NapCatWinBootMain.exe"]:
        try:
            subprocess.run(["taskkill", "/F", "/IM", name],
                           capture_output=True, timeout=5)
        except:
            pass
    time.sleep(2)


def check(port):
    try:
        s = socket.socket(); s.settimeout(2)
        r = s.connect_ex(("127.0.0.1", port)); s.close()
        return r == 0
    except:
        return False


def start_napcat():
    print("  [NapCat] 启动 QQ...")
    try:
        subprocess.Popen(
            [os.path.join(NAPCAT_DIR, "NapCatWinBootMain.exe"), QQ_ACCOUNT],
            cwd=NAPCAT_DIR
        )
    except Exception:
        subprocess.Popen(
            ["powershell", "-Command",
             f"Start-Process '{NAPCAT_DIR}\\NapCatWinBootMain.exe' '{QQ_ACCOUNT}' -WorkingDirectory '{NAPCAT_DIR}'"]
        )

    # 等几秒让二维码生成，然后自动打开
    qr_path = os.path.join(NAPCAT_DIR, "versions", "9.9.26-44498", "resources",
                           "app", "napcat", "cache", "qrcode.png")
    time.sleep(5)
    if os.path.exists(qr_path):
        os.startfile(qr_path)
        print("  [NapCat] 二维码已打开，请用手机QQ扫码")
    else:
        print("  [NapCat] 等待二维码生成...")


def start_server():
    print("  [Server] 启动...")
    subprocess.Popen([sys.executable, "server.py"], cwd=BASE, creationflags=NO_WINDOW)


def start_bridge():
    print("  [Bridge] 启动...")
    subprocess.Popen([sys.executable, "qq_bridge.py"], cwd=BASE, creationflags=NO_WINDOW)


def wait_for(port, timeout=45, label=""):
    for i in range(timeout):
        if check(port):
            print(f"  [{label}] :{port} OK ({i+1}s)")
            return True
        time.sleep(1)
    print(f"  [{label}] :{port} TIMEOUT")
    return False


def main():
    try:
        print("=" * 50)
        print(f"  Life Agent 启动中...")
        print(f"  QQ: {TARGET_QQ} -> {QQ_ACCOUNT}")
        print("=" * 50)

        kill_old()
        print("  旧进程已清理")

        start_napcat()
        wait_for(3001, 60, "NapCat")

        start_server()
        wait_for(7860, 15, "Server")

        start_bridge()
        wait_for(7870, 10, "Bridge")

        print()
        print("=" * 50)
        print(f"  全部启动！")
        print(f"  网页: http://127.0.0.1:7860")
        print(f"  QQ:  用 {TARGET_QQ} 给 {QQ_ACCOUNT} 发消息")
        print(f"  保活中，Ctrl+C 停止")
        print("=" * 50)
        print()

        # 保活
        services = [
            ("NapCat", 3001, start_napcat),
            ("Server", 7860, start_server),
            ("Bridge", 7870, start_bridge),
        ]
        fails = {n: 0 for n, _, _ in services}

        while True:
            time.sleep(CHECK)
            for name, port, restart in services:
                if not check(port):
                    fails[name] += 1
                    print(f"[watch] {name} 无响应(第{fails[name]}次)，重启...")
                    restart()
                    time.sleep(8)
                else:
                    fails[name] = 0
    except KeyboardInterrupt:
        print("\n[exit] 停止...")
        kill_old()
    except Exception as e:
        print(f"\n[error] {e}")
        traceback.print_exc()
        input("按 Enter 退出...")


if __name__ == "__main__":
    main()
