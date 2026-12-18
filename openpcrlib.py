import time
import sys
import os
import collections
import platform

current_os = platform.system()
if current_os not in ["Linux", "Darwin"]:
    print("OpenPyCR uses system calls that are only available on Linux/macOS platforms. Your platform -",
            sys.platform,"- is probably incompatible.", file=sys.stderr)

if current_os == "Darwin":
    import fcntl
    if not hasattr(os, "posix_fadvise"): 
        os.posix_fadvise = lambda w,x,y,a: None
else:
    if sys.version_info[:2] < (3,3):
        import ctypes
        try:
            os.POSIX_FADV_NORMAL     = 0
            os.POSIX_FADV_RANDOM     = 1
            os.POSIX_FADV_SEQUENTIAL = 2
            os.POSIX_FADV_WILLNEED   = 3
            os.POSIX_FADV_DONTNEED   = 4
            os.POSIX_FADV_NOREUSE    = 5
            libc = ctypes.CDLL("libc.so.6")
            os.posix_fadvise = libc.posix_fadvise
        except OSError:
            if not hasattr(os, "posix_fadvise"): os.posix_fadvise = lambda w,x,y,a:None

class OpenPCRError(Exception):
    pass

class OpenPCR:
    def __init__(self,devicepath=''):
        if not devicepath:
            self.devicepath = '/Volumes/OPENPCR/' if platform.system() == "Darwin" else '/media/OPENPCR/'
        else:
            self.devicepath = devicepath
        self.active = False

    @property
    def ready(self):
        return os.path.exists(self.devicepath) and os.path.exists(os.path.join(self.devicepath,"STATUS.TXT"))
        
    def sendprogram(self, program, status_callback=lambda x:None):
        if not self.ready:
            raise OpenPCRError("Cannot send program as device is not ready.")

        # デバイスの現在の状態を取得
        current_status = self.readstatus()
        current_nonce = current_status['nonce']
        
        # 1〜100の間で循環する新しい nonce を生成
        NewNonce = current_nonce + 1 if current_nonce < 100 else 1
        
        dissectedprogram = collections.OrderedDict([x.split("=",1) for x in program.split("&")])
        dissectedprogram['d'] = str(NewNonce)
        self._sendprogram('&'.join(['='.join([x,y]) for x,y in dissectedprogram.items()]))

        status_callback("Waiting for four seconds for OpenPCR to resume responding.")
        time.sleep(4)
        
        started_waiting = time.time()
        Status = None
        while time.time() - started_waiting < 10:
            try:
                Status = self.readstatus()
                # デバイス側が新しい nonce を返してきたら送信成功
                if Status and Status['nonce'] == NewNonce:
                    break
            except (ValueError, KeyError, IOError):
                pass
            status_callback("Still waiting for OpenPCR to respond..")
            time.sleep(0.5)
        
        if Status and Status['nonce'] == NewNonce:
            status_callback("Program successfully sent.")
        else:
            status_callback("Program sent to device. (Please check the OpenPCR screen for start confirmation)")

    def _sendprogram(self,program):
        cleaned_program = program.strip().replace('\r\n', '\n').replace('\n', '\r\n')
        filepath = os.path.join(self.devicepath, 'CONTROL.TXT')
        with open(filepath, mode='w', newline='\r\n', encoding='utf-8') as Fout:
            Fout.write(cleaned_program)
            Fout.flush()
            try:
                os.fsync(Fout.fileno())
            except OSError:
                pass

    def test(self):
        self.sendprogram('s=ACGTC&c=start&n=OpenPyCR Test Program&p=(20[10|45|TestStep1][20|25|TestStep2])')

    def stop(self):
        self.sendprogram('s=ACGTC&c=stop')

    def ncc(self):
        '''Low-level. Pure-python non-caching file reader compatible with Linux and macOS.'''
        if not self.ready:
            raise OpenPCRError("Device not ready, cannot read status.")
        filen = os.path.join(self.devicepath, 'STATUS.TXT')
        
        # Macのディスクキャッシュを徹底的に無効化してファイルを読み込む
        with open(filen, "rb") as InF:
            if platform.system() == "Darwin":
                # F_NOCACHE = 48 (Macのキャッシュ無効化フラグ)
                try:
                    fcntl.fcntl(InF.fileno(), 48, 1)
                except OSError:
                    pass
            else:
                if hasattr(os, "POSIX_FADV_DONTNEED"):
                    os.posix_fadvise(InF.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
                    
            fc = InF.read()
            
        # バイト列をnull文字で分割してから正しくデコード
        return fc.split(b"\0", 1)[0].decode('utf-8', errors='ignore')

    def readstatus(self):
        'Calls ncc and translates output into a dictionary of values.'
        statustxt = self.ncc()
        status = dict([x.split("=") for x in statustxt.split("&")])
        statusd = {'state': status.get('s','Unknown'),
                   'job': status.get('t','Unknown'),
                   'blocktemp': float(status.get('b',0)),
                   'lidtemp': float(status.get('l',0)),
                   'elapsedsecs': int(status.get('e',0)),
                   'secsleft': int(status.get('r',0)),
                   'currentstep': status.get('p','Unknown'),
                   'cycle': int(status.get('c',0)),
                   'program': status.get('n','Unknown'),
                   'nonce': int(status.get('d',-1)),
                   }
        self.active = False if statusd['state'] in ['Complete','Inactive'] else True
        if statusd['nonce'] == -1:
            raise IOError("Received no program-identifier number from device - failure to communicate/reprogram?") 
        
        statusd['minsleft'] = statusd['secsleft'] // 60
        statusd['hoursleft'] = statusd['minsleft'] // 60
        extramins = statusd['minsleft'] - (statusd['hoursleft'] * 60)
        extrasecs = statusd['secsleft'] - (statusd['minsleft'] * 60)
        statusd['timeleft'] = '{0}:{1}:{2}'.format(statusd['hoursleft'], extramins, extrasecs)
        statusd['currenttime'] = time.strftime("%H:%M:%S",time.localtime())
        return statusd

    def csvstatus(self,keyorder = ['currenttime','elapsedsecs','cycle','blocktemp']):
        return ', '.join(['{'+k+'}' for k in keyorder]).format(**self.readstatus())

    def printstatus(self):
        'Calls readstatus and prints useful information to stdout.'
        S = self.readstatus()
        if S['state'] == 'complete':  print("Program complete.")
        elif S['state'] == 'stopped': print("System idle. No program running.")
        elif S['state'] == "Unknown": print("System state unknown.")
        else:
            print(('Current Program: {program}\n'
                   "Step '{currentstep}' of cycle {cycle}\n"
                   "Currently: {job}\n"
                   "Block: {blocktemp}°C, Lid: {lidtemp}°C\n"
                   "Remaining Time: {timeleft}").format(**S))
