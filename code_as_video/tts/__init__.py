"""声を録る道具（プロバイダ）の登録簿。

プロバイダは synth(text, role, speed) -> (samples: list[float] | numpy配列, sample_rate) を持つクラス。
声を録り終えたら、close() があれば呼ぶ（別プロセスを使う道具のため）。
足すときは、このフォルダにファイルを置き、PROVIDERS に名前を登録する（docs/extending.md）。
"""


def get(name, **opts):
    if name == 'silent':
        from .silent import Silent
        return Silent(**opts)
    if name == 'irodori':
        from .irodori import Irodori
        return Irodori(**opts)
    if name == 'kokoro':
        from .kokoro import Kokoro
        return Kokoro(**opts)
    if name == 'command':
        from .command import Command
        return Command(**opts)
    raise ValueError(f'知らない TTS: {name}（irodori / kokoro / silent / command）')


PROVIDERS = ('irodori', 'kokoro', 'silent', 'command')
