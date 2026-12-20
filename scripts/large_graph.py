"""多数の接続がある共通台本を標準出力へ。座標や分割位置は指定しない。"""
import argparse
import json
from random import Random


def example(size):
    """24項目は4種類の関係が混在する図、64項目は自分を含む全組合せ。"""
    pairs = [(i, j) for i in range(size) for j in range(size)]
    if size == 24:
        rng = Random('phase7:24:0.95')
        pairs = [(i, j) for i, j in pairs if j == (i + 1) % size or rng.random() < .95]
        rng.shuffle(pairs)
    labels = ('登録済', '確認用', '保存', '復元') if size == 24 else ('確認用',)
    nodes = [dict(id=f'n{i}', label=f'確認項目{i:02}' if size == 24 else '確認する項目',
                  detail='すべての文字を見せる', text=f'{i}番です。') for i in range(size)]
    edges = [{'from': f'n{i}', 'to': f'n{j}', 'label': labels[k % len(labels)]}
             for k, (i, j) in enumerate(pairs)]
    scene = dict(id='line', type='graph', headline='並び順', nodes=nodes, edges=edges)
    return dict(format='story-v1', slug='demo', title='読み上げ順', scenes=[scene])


def dispatch():
    """架空の64拠点。自分自身を含むすべての配送先に異なる3桁のコードを振る。"""
    raw = example(64)
    raw.update(title='拠点別の配送コード', slug='dispatch')
    sc = raw['scenes'][0]
    sc.update(headline=raw['title'], id='routes')
    districts = ('北浜', '月見', '若葉', '青山', '千鳥', '朝日', '南丘', '夕凪')
    sites = ('駅前', '中央', '公園前', '市場前', '西口', '郵便局前', '市役所前', '東口')
    for i, node in enumerate(sc['nodes']):
        area = districts[i // 8]
        node.update(label=f'{area}{i % 8 + 1}号', detail=f'{area}・{sites[i % 8]}', text=f'{i+1}番です。')
    for i, edge in enumerate(sc['edges']):
        edge['label'] = f'{i:03X}'
    return raw


def guided():
    """1枚目の始点行と交点、続きの上下段で同じ始点から出る2つの配送コード。"""
    raw = dispatch()
    raw['slug'] = 'guided'
    raw['scenes'][0]['highlights'] = [
        {'node': 'n0'}, {'from': 'n4', 'to': 'n6'},
        {'from': 'n4', 'to': 'n37'}, {'from': 'n4', 'to': 'n59'},
    ]
    return raw


def itinerary():
    """同じ始点から説明中の表と、続きの上下段へ。矢印の入力順と逆に読む。"""
    raw = dispatch()
    raw['slug'] = 'itinerary'
    scene = raw['scenes'][0]
    scene['highlights'] = 'sequence'
    scene['nodes'][4]['text'] = '北浜5号から、若葉三番、北浜駅前、夕凪四番、千鳥六番の順に送ります。'
    for i, term in [(18, '若葉三番'), (0, '北浜駅前'), (59, '夕凪四番'), (37, '千鳥六番')]:
        scene['nodes'][i]['aliases'] = [term]
    return raw


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('size', choices=('24', '64', 'dispatch', 'guided', 'itinerary'))
    size = parser.parse_args().size
    samples = {'dispatch': dispatch, 'guided': guided, 'itinerary': itinerary}
    raw = samples[size]() if size in samples else example(int(size))
    print(json.dumps(raw, ensure_ascii=False, indent=2))
