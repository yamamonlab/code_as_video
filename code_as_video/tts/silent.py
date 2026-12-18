"""声なし。字数から長さを見積もって無音を返す（声の道具がない環境での確認・テスト用）。"""


class Silent:
    name = 'silent (無音・字数からの見積もり)'

    def __init__(self, chars_per_second=5.5, **_):
        self.cps = chars_per_second

    def synth(self, text, role, speed):
        sr = 24000
        dur = max(0.6, len(text) / self.cps / max(speed, 0.1))
        return [0.0] * int(dur * sr), sr
