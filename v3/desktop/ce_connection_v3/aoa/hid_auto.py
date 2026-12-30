"""Fixed, one-shot reports. Neither coordinates nor keys come from the peer."""
import secrets
from .hid import keyboard_bytes, mouse_bytes, touch_bytes


class AutoCheck:
    def __init__(self,touch=False):
        self.touch=touch
        self.step = -1
        self.seq = self.nonce = self.previous = 0
        self.used = set()
        self.skips = []
        self.deadline = self.pulse = self.step_deadline = float('inf')
        self.echoed = self.focused = self.sent = False

    def expired(self, now):
        if now >= self.pulse:
            return 12
        if now >= self.deadline or now >= self.step_deadline:
            return 4
        return 0

    def accept(self, signal, control_id, now):
        if (type(signal) is not dict or signal.keys() != {'v','id','step','seq','nonce','skip'}
                or any(type(n) is not int or not 0 <= n <= 2147483647 for n in signal.values())
                or signal['v'] != 2 or not 0 < signal['id'] == control_id
                or signal['skip'] not in (0,14,15) or ((self.touch or signal['step']<2) and signal['skip'])
                or signal['seq'] != self.seq + 1 or signal['step'] > 4 or self.expired(now)):
            return False
        self.pulse = now + .5
        self.seq += 1
        step = signal['step']
        if step != self.step:
            if (step != self.step + 1 or (self.step >= 0 and not self.sent)
                    or signal['nonce'] != self.nonce):
                return False
            self.step = step
            self.skips.append(signal['skip'])
            self.previous = self.nonce
            self.nonce = secrets.randbelow(2147483647) + 1
            while self.nonce in self.used:
                self.nonce = secrets.randbelow(2147483647) + 1
            self.used.add(self.nonce)
            self.deadline = now + .3
            self.step_deadline = now + 5
            self.echoed = self.focused = self.sent = False
        elif signal['skip'] != self.skips[-1]:
            return False
        elif signal['nonce'] == self.nonce:
            self.echoed = True
            # A skipped step has no HID side effects and needs no UI dispatch.
            if self.skips[-1]:
                self.sent = True
                self.deadline = float('inf')
        elif self.echoed or signal['nonce'] != self.previous:
            return False
        return True

    def perform(self, hid, valid):
        if self.sent or not self.focused or not self.echoed or not valid():
            return
        self.sent = True
        if self.touch:
            x,y=((16384,16384),(9830,9830),(22937,9830),(9830,22937),(22937,22937))[self.step]
            try:
                hid.touch(touch_bytes(x,y,True))
            finally:
                hid.touch(touch_bytes(x,y,False))
        elif self.skips[-1]:
            pass
        elif self.step == 0:
            try:
                hid.keyboard(keyboard_bytes(2, ()))
            finally:
                hid.keyboard(keyboard_bytes(0, ()))
        elif self.step == 1:
            hid.mouse(mouse_bytes(30, 0))
        elif self.step in (2,3):
            try:
                hid.mouse(mouse_bytes(0, 0, 1))
                if self.step == 3 and valid():
                    hid.mouse(mouse_bytes(32, 0, 1))
            finally:
                hid.mouse(mouse_bytes(0, 0))
        elif self.step == 4:
            hid.mouse(mouse_bytes(0, 0, 0, 1))
        self.deadline = float('inf')

    def summary(self, test):
        keys={'v','steps','result','cause','items','ms'}
        if self.touch:keys.add('error_bp')
        if (type(test) is not dict or test.keys()!=keys
                or any(type(test[k]) is not int for k in ('v','steps','result','cause'))
                or test['v']!=2 or test['result'] not in (1,2,3)):
            return {}
        items, ms = test['items'], test['ms']
        for values, limit in ((items,15),(ms,60000)):
            if (type(values) is not list or len(values)!=5
                    or any(type(n) is not int or not 0<=n<=limit for n in values)):
                return {}
        cause, result = test['cause'], test['result']
        if (test['steps']!=items.count(0) or (result==1 and test['steps']!=5)
                or cause not in (*range(11),14,15) or (result==1)!=(cause==0)
                or (result==2)!=(cause in (1,2,3))
                or (result==1 and (self.step!=4 or not self.sent))):
            return {}
        for index, code in enumerate(items):
            if index>self.step:
                if code==13 or (result==2 and code==cause and index==self.step+1):continue
                return {}
            if index<self.step and code==13:return {}
            if self.skips[index] and code!=self.skips[index] and not (index==self.step and result!=1):
                return {}
            if code==0 and (self.skips[index] or (index==self.step and not self.sent)):return {}
            if code in (14,15) and code!=self.skips[index] and not (index==self.step and cause==15):
                return {}
        extra={}
        if self.touch:
            errors=test['error_bp']
            if (type(errors) is not list or len(errors)!=5
                    or any(type(n) is not int or not -1<=n<=10000 for n in errors)
                    or any(code==0 and not 0<=n<=300 for code,n in zip(items,errors))
                    or any(code==13 and n!=-1 for code,n in zip(items,errors))):
                return {}
            extra['hid_error_bp']=tuple(errors)
        return dict(**extra,hid_result=result,hid_steps=test['steps'],hid_cause=cause,
                    hid_items=tuple(items),hid_ms=tuple(ms))
