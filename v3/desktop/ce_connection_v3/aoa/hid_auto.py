"""Fixed, one-shot reports. Neither coordinates nor keys come from the peer."""
import secrets
from .hid import keyboard_bytes, mouse_bytes


class AutoCheck:
    def __init__(self):
        self.step = -1
        self.seq = self.nonce = self.previous = 0
        self.used = set()
        self.deadline = self.pulse = self.step_deadline = float('inf')
        self.echoed = self.focused = self.sent = False

    def expired(self, now):
        if now >= self.pulse:
            return 12
        if now >= self.deadline or now >= self.step_deadline:
            return 4
        return 0

    def accept(self, signal, control_id, now):
        if (type(signal) is not dict or signal.keys() != {'v','id','step','seq','nonce'}
                or any(type(n) is not int or not 0 <= n <= 2147483647 for n in signal.values())
                or signal['v'] != 1 or not 0 < signal['id'] == control_id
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
            self.previous = self.nonce
            self.nonce = secrets.randbelow(2147483647) + 1
            while self.nonce in self.used:
                self.nonce = secrets.randbelow(2147483647) + 1
            self.used.add(self.nonce)
            self.deadline = now + .3
            self.step_deadline = now + 5
            self.echoed = self.focused = self.sent = False
        elif signal['nonce'] == self.nonce:
            self.echoed = True
        elif self.echoed or signal['nonce'] != self.previous:
            return False
        return True

    def perform(self, hid, valid):
        if self.sent or not self.focused or not self.echoed or not valid():
            return
        self.sent = True
        center = 16384
        if self.step == 0:
            try:
                hid.keyboard(keyboard_bytes(2, ()))
            finally:
                hid.keyboard(keyboard_bytes(0, ()))
        elif self.step == 1:
            hid.mouse(mouse_bytes(13762, center))
            if valid():
                hid.mouse(mouse_bytes(center, center))
        elif self.step in (2,3):
            x = center
            try:
                hid.mouse(mouse_bytes(x, center, 1))
                if self.step == 3 and valid():
                    x = 21299
                    hid.mouse(mouse_bytes(x, center, 1))
            finally:
                hid.mouse(mouse_bytes(x, center))
        elif self.step == 4:
            hid.mouse(mouse_bytes(center, center, 0, 1))
        self.deadline = float('inf')
