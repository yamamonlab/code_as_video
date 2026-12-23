"""町の音。カリンバの曲を通して流し、足音・手紙・判子を声の時刻に合わせる。"""
CHORDS = [[60, 64, 67, 72], [57, 60, 64, 69], [53, 57, 60, 65], [55, 59, 62, 67]]
ORDER = [0, 2, 1, 3, 2, 1, 3, 2]


def sound(bed, film):
    beat, k = 60 / 104 / 2, 0
    while k * beat < film.total - 1.8:
        c = CHORDS[k // 8 % 4]
        bed.note(k * beat, c[ORDER[k % 8]] + 12, volume=.09, pan=.4 * (-1) ** k)
        if k % 4 == 0:
            bed.note(k * beat, c[0] - 12, length=1.6, volume=.17)
        k += 1
    for i, n in enumerate([60, 64, 67, 72, 76]):   # 締めの和音
        bed.note(film.total - 1.7 + i * .06, n + 12, length=1.5, volume=.12)

    def steps(a, b):
        while a < b:
            bed.noise(a, .07, 150, 1400, .14, .2, lambda x: (1 - x) ** 5)
            a += .185

    def fly(t, length=.8):
        bed.noise(t, length, 500, 4200, .08)

    p = lambda sid, i, word=None, shift=0: film.at(sid, i, word, shift)
    # 1 名前では、たどり着けない
    for i in range(11):
        bed.noise(p('s01', 0, 'example', i * .1), .03, 1500, 7000, .08, 0, lambda x: 1 - x)
    bed.note(p('s01', 0, '開き'), 84, volume=.16)
    for i in range(9):
        bed.note(p('s01', 2, '数字', .1 + i * .06), 72 + i, length=.4, volume=.06, pan=i / 9 - .5)
    bed.note(p('s01', 2, '住所'), 88, volume=.16)
    bed.thud(p('s01', 3, 'DNS'))
    fly(p('s01', 4, '電話帳', -.3), .5)
    # 2 係が、順番にたずねて回る
    fly(p('s02', 0, 'まず'), 1.5)
    bed.note(p('s02', 1, '知り'), 58, volume=.16)
    bed.note(p('s02', 1, '知り', .25), 54, volume=.16)
    steps(p('s02', 2, None, .2), p('s02', 3, None, -.4))
    steps(p('s02', 4, None, .1), p('s02', 5, None, -.6))
    steps(p('s02', 5, '$'), p('s02', 6, None, .8))
    steps(p('s02', 7), p('s02', 7, None, 1.4))
    for i, word, note in ((3, 'ドットコム', 79), (5, 'example.com', 81), (6, '住所', 84)):
        bed.note(p('s02', i, word, .4 if i == 5 else 0), note, length=.7, volume=.16)
    for i, word, late in ((3, '教え', .5), (5, '教え', .4), (6, '答え', .2)):
        bed.thud(p('s02', i, word, late), pan=.4)
    fly(p('s02', 7, None, 1.5))
    for i in range(12):
        bed.noise(p('s02', 8, None, .25 + i * .12), .08, 2500, 7500, .05, 0)
    fly(p('s02', 9, None, .35), .7)
    fly(p('s02', 9, None, 1.15), .7)
    bed.note(p('s02', 9, 'すぐ'), 88, volume=.18)
    # 3 名前を、住所に直す仕事
    steps(p('s03', 0), p('s03', 1, None, -.1))
    bed.note(p('s03', 0, '住所'), 88, volume=.2)
    for word, note in (('ルート', 72), ('ドットコム', 76), ('担当', 79)):
        bed.thud(p('s03', 1, word), volume=.3)
        bed.note(p('s03', 1, word), note, volume=.16)
    steps(p('s03', 2, '見えない', -1), film.end('s03') - 1)
