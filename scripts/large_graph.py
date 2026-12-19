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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('size', type=int, choices=(24, 64))
    print(json.dumps(example(parser.parse_args().size), ensure_ascii=False, indent=2))
