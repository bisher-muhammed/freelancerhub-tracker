import win32gui
import win32process
import psutil

def get_active_window_info():
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None
    
    window_title = win32gui.GetWindowText(hwnd)

    _, pid = win32process.GetWindowThreadProcessId(hwnd)

    try :
        process = psutil.Proccess(pid)
        process_name = process.name()
    except Exception:
        process_name = None
    
    return {
        "title":window_title,
        "process":process_name,
        "pid":pid
    }