# 法政大学シラバス教室検索

法政大学 Web シラバスのスマートフォン表示ページから、授業コード・曜日時限・キャンパス・教室名称を抽出するための小さな Python CLI です。

## できること

- 学部コードと年度を指定して「全科目一覧」から教室情報を一覧化
- 授業コード、科目名・教員名などのキーワード、キャンパス、曜日時限で絞り込み
- キャンパス・曜日・時限を指定して、授業で使用していない空き教室を一覧化
- `preview.php` の授業詳細 URL を直接指定して 1 件だけ確認
- CSV または JSON Lines で出力

> 注意: 空き教室検索は「取得したシラバス内に登場する同キャンパスの教室」のうち、指定した曜日・時限で授業使用が確認できない教室を出します。全学部の状況に近づけたい場合は、対象キャンパスで授業を開講している学部コードを複数指定してください。教室は変更される場合があるため、授業参加前や教室利用前には必ず Web シラバスや Hoppii 等の最新情報を確認してください。

## 使い方

### 授業コードで教室を調べる

```bash
python hosei_classrooms.py --faculty-code AH --year 2026 --class-code C2211
```

### 科目名や教員名で探す

```bash
python hosei_classrooms.py --faculty-code AH --year 2026 --query 地域経済
```

### キャンパス・曜日・時限から空き教室を調べる

```bash
python hosei_classrooms.py --faculty-code AH --year 2026 --free-classrooms --campus 市ヶ谷 --day 火 --period 2
```

複数学部のシラバスをまとめて見たい場合は `--faculty-code` を複数回指定します。

```bash
python hosei_classrooms.py --faculty-code AH --faculty-code AB --year 2026 --free-classrooms --campus 市ヶ谷 --day 火 --period 2
```

### CSV に出力する

授業一覧を CSV に出力します。

```bash
python hosei_classrooms.py --faculty-code AH --year 2026 --csv classrooms.csv
```

空き教室一覧も CSV に出力できます。

```bash
python hosei_classrooms.py --faculty-code AH --year 2026 --free-classrooms --campus 市ヶ谷 --day 火 --period 2 --csv free_rooms.csv
```

### 授業詳細 URL を直接調べる

```bash
python hosei_classrooms.py --url 'https://syllabus.hosei.ac.jp/web/preview.php?gakubueng=AH&nendo=2026&no_id=2622773&radd=&t_mode=sp'
```

## 学部コードの見つけ方

Web シラバスの学部ページ URL に含まれる `gakubueng` が学部コードです。

例: `https://syllabus.hosei.ac.jp/web/head.php?gakubueng=AH&t_mode=sp` の場合、学部コードは `AH` です。

## テスト

```bash
python -m unittest
```
