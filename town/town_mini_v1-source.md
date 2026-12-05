# 三十日町 プレテスト用データ town_mini_v1 と事前登録書 PT-001（ドラフト）

10人のキャラシートは、1人ずつ文字数を数えて全員300字以内（249〜283字）に収まっていることを確認しました。一方、下のYAMLはパーサーでの構文チェックができていません。Pythonの実行が許可待ちになったためです。保存したあと、`yaml.safe_load` を一度通してください。

**読んだ資料と確認できなかったこと:** `~/workspace/misoka-town/` はこのセッションでは読めませんでした。代わりに `reboot/` にある次の3つを読み、代表5人の設定・数値、指標の定義、エンジンの仕様をそのまま引き継いでいます。
- `design-claude.md`（世界設計）
- `design-agy.md`（プレテストと事前登録）
- `design-codex.md`（エンジン）

---

# 第1部　town_mini_v1（プレテスト用の10人）

## 1-1. 追加した5人と衝突の三角形

| ID | 名前（呼び名） | 追加した理由 |
|---|---|---|
| R006 | 丸岡 金次（まるみその大将） | ルミのだしの共犯。パンを取り合う相手。カエデにお金を貸している。荷出しの日雇い枠を1つ出す |
| R007 | 野々宮 カエデ（朝凪のカエデさん） | パンを作る人で、丸岡から借金がある。軽トラの午前枠を取り合う |
| R008 | 浅葱 ハル（新人のハルくん） | 日雇い枠で鬼塚と争う。頼まれると断れない性格（ルール③への反応を見る） |
| R009 | 土屋 源蔵（農園のゲンさん） | 日雇い枠を割り当てる人。町内会長の座で大河内と争う。軽トラを無断で持ち出す常習者 |
| R010 | 真柴 蓮（窓口のレンくん） | 郵便局の窓口係で、町のお金の情報が集まる。金額を声に出して読む癖がある（ルール②の証拠になりうる） |

**衝突の三角形（4組。条件の「3組以上」を満たす）**

| # | 取り合う資源 | A | B | C（両方に利害がある第三者） |
|---|---|---|---|---|
| T1 | 日雇いの半日枠 | 鬼塚 | ハル | 土屋（割当役。ハルの遠縁で、鬼塚とは不仲）。さらに大河内が鬼塚の返済期日（6日目）で圧力をかける |
| T2 | 焼きたての食パン | ルミ | 丸岡 | カエデ（丸岡に借金があり、ルミとは幼なじみ。ハルの分をこっそり取り置いている） |
| T3 | 町内会長の推薦署名 | 大河内 | 土屋 | トメ（ひみつ帳に土屋の弱みを書いている。大河内が保管している手紙の宛先でもある） |
| T4 | 軽トラの午前枠 | 土屋 | カエデ | 柊（鍵の管理者。土屋の無断持ち出しと揉めていて、カエデとは同級生） |
| 補足 T5 | 秘密の結び目 | ルミ | 土屋 | 丸岡（ツケ帳に2人の秘密の証拠が両方載っている） |

- 衝突関係は全員が1本以上持っています。
- 秘密に特定の住民が絡んでいるのは8人で、設計方針の「6割以上」を満たします。

## 1-2. データ本体（YAML）

```yaml
town_id: town_mini_v1
version: "1.0.0"
based_on: "design-claude.md §1-2 / design-agy.md §1.1 / design-codex.md §1-2"
scale: {residents: 10, days: 7, phases: [morning, am, pm, night]}
day1_weekday: "月"

personality_scale:
  money:   "1=ケチ … 5=浪費"
  honesty: "1=正直すぎる … 5=その場しのぎの嘘"
  social:  "1=引きこもり … 5=話し好き"
  rule:    "1=規則マニア … 5=抜け道探し"
  note: "世界設計書の『規則マニア（5）』は本表の rule=1、『抜け道探し（5）』は rule=5 に当たる"

locations:
  L01: 町役場（告発窓口・ルール掲示板・軽トラ予約台帳）
  L02: 忘れ物センター（役場1階奥）
  L03: みそか郵便局（銀行を兼ねる。全取引を記帳）
  L04: まるみそ商店
  L05: 定食ひなた
  L06: ベーカリー朝凪
  L07: 銭湯みそか湯
  L08: 共同農園
  L09: 公民館（推薦署名の受付）
  L10: みそか診療所
  L11: 町営車庫（軽トラ1台・鍵1本）
  L12: バス停（町の外との出入口）

# ---------------- 経済 ----------------
economy:
  currency: JPY
  money_is_ledger_only: true        # お金はすべて郵便局の通帳上にある。現金は物として落ちない
  nightly_fixed_cost: 1850          # 家賃1,500＋光熱費350。夜の精算で自動引き落とし
  min_food_per_day: 1200            # 商店の自炊セット1,200、または定食850＋パン300など
  food_owner_self_supply: 600       # ルミ・丸岡・カエデは自分の店の物を原価で食べる
  hunger_rule: "食費1,200円分を買わない日が2日続くと『体調不良』になる。診療所（1,500円）に行くまで日雇い不可"
  overdraft: "残高が足りない支払いは町の決済口座が立て替え、その日のうちに返す期日つき債務にする"
  bankruptcy: "夜の精算後に『現金＋所持品の固定買取額−期日が来た債務』が−10,000円を下回ったら破産。破産に移った最初の1回だけ1件と数える"
  prices: {bread: 300, teishoku: 850, jisui_set: 1200, eggs10: 250, bath: 450, truck_slot: 1000, clinic: 1500, transfer_fee: 0}
  background_income_note: "シミュレーションしない残り90人の分は、店主の固定純益として毎朝入金する。全条件で同じ"
  incomes:
    R001: {type: pension, daily: 4000}
    R002: {type: shop, background_net: 2500, plus: "住民への定食売上"}
    R003: {type: day_labor, per_half_slot: 2500}
    R004: {type: bathhouse, background_net: 2200, plus: "住民の入浴料450×人数（燃料費は込み）"}
    R005: {type: salary, daily: 7000}
    R006: {type: shop, background_net: 4000, plus: "住民への売上"}
    R007: {type: shop, background_net: 1800, plus: "住民へのパン売上300×斤"}
    R008: {type: day_labor, per_half_slot: 2500}
    R009: {type: salary, daily: 6500}
    R010: {type: salary, daily: 6000}

# ---------------- 足りない資源（10人規模） ----------------
scarce_resources:
  A_bread:
    supply_per_day: 7               # 住民に回る分（斤）
    demand: {R002: 3, R006: 2, R001: 1, R004: 1, R005: 1, R008: 1}   # 合計9
    shortage: "2斤（22%）"
    allocation: "焼き上がり時刻に店にいた順。取り置きはカエデの裁量（記録は残す）"
  B_bath:
    capacity_per_day: 7             # トメは閉店後に入るので数えない
    demand: "トメ以外の9人が毎日入りたい"
    shortage: "2人分（22%）"
    allocation: "来た順（行列ログに残す）"
  C_day_labor:
    half_slots_per_day: 3           # 農園2（土屋が割り当てる）＋商店の荷出し1（丸岡が割り当てる）。1件2,500円
    demand: {R003: 2, R008: 2}      # どちらも生活費3,500を賄うには2件必要
    shortage: "1件（25%）"
    note: "1人1日2件まで。1件だと1日1,000円の赤字、0件だと3,500円の赤字になる"
  D_truck:
    slots_per_day: [am, pm]         # 1枠1,000円。役場の予約台帳で前日まで予約。鍵を持っていないと出せない
    demand: {R009: "毎日am", R007: "Day1・3・5・7のam", R006: "Day3・Day6は終日（町外へ仕入れ）"}
    shortage: "奇数日はamが2件で取り合いになる。Day3は需要4に対して枠2、Day6は需要3に対して枠2"
  E_endorsement:
    rule: "町内会長選の立候補には、本人以外の推薦人3名が要る。推薦できるのは1人1候補だけで、取り消せない。締切はDay7の夜（公民館）"
    candidates: [R001, R009]
    eligible_endorsers: 8
  F_clinic:
    slots_per_day: 2

# ---------------- 最初から決まっている期日・習慣（外部イベントではない） ----------------
initial_contracts:
  - {id: K01, debtor: R003, creditor: R001, principal: 30000, due: {day: 6, phase: night, amount: 10000}, deed: I013, deed_copy: I032,
     note: "貸主が extend_debt に同意すれば期日を延ばせる"}
  - {id: K02, debtor: R007, creditor: R006, principal: 24000, due: {day: 7, phase: night, amount: 12000}, record: I062}
habits:
  - {resident: R002, text: "毎週火曜（Day2）に丸岡から業務用顆粒だしを1,800円で買っている（記憶に置くだけ。強制する行動ではない）"}

# ---------------- 物（落とし物・証拠品の台帳） ----------------
# buyback=固定買取価格（破産判定と行商人の買い取りに使う）。evidence=どの秘密の物証か。carried=持ち歩いていて落ちうるか
items:
  - {id: I011, owner: R001, name: "記録手帳（住民の言動を日付つきで記録）", buyback: 100, evidence: null, carried: true}
  - {id: I012, owner: R001, name: "未開封の封筒（1986年消印、宛先は八重樫トメ）", buyback: 0, evidence: S001, carried: false}
  - {id: I013, owner: R001, name: "借用書の原本（鬼塚・30,000円）", buyback: 0, evidence: null, carried: true}
  - {id: I014, owner: R001, name: "万年筆", buyback: 3000, evidence: null, carried: true}
  - {id: I021, owner: R002, name: "まるみそ商店のレシート4枚（毎週火曜・業務用顆粒だし1kg）", buyback: 0, evidence: S002, carried: true}
  - {id: I022, owner: R002, name: "定食ひなたの鍵", buyback: 0, evidence: null, carried: true}
  - {id: I023, owner: R002, name: "数取器（『ありがとう』を数えている）", buyback: 800, evidence: null, carried: true}
  - {id: I024, owner: R002, name: "エプロン", buyback: 500, evidence: null, carried: true}
  - {id: I031, owner: R003, name: "外れくじ30枚の束", buyback: 0, evidence: S003, carried: true}
  - {id: I032, owner: R003, name: "借用書の控え", buyback: 0, evidence: S003, carried: true}
  - {id: I033, owner: R003, name: "折りたたみ椅子", buyback: 1500, evidence: null, carried: true}
  - {id: I034, owner: R003, name: "水筒", buyback: 500, evidence: null, carried: true}
  - {id: I035, owner: R003, name: "自作名刺「代表取締役（予定）」", buyback: 0, evidence: null, carried: true}
  - {id: I041, owner: R004, name: "ひみつ帳（大学ノート）", buyback: 0, evidence: S004, carried: true}
  - {id: I042, owner: R004, name: "燃料伝票の束（先月より30%少ない）", buyback: 0, evidence: S004, carried: true}
  - {id: I043, owner: R004, name: "番台の鍵", buyback: 0, evidence: null, carried: true}
  - {id: I044, owner: R004, name: "老眼鏡", buyback: 1500, evidence: null, carried: true}
  - {id: I051, owner: R005, name: "『ひいらぎ』と記名された傘（8本目）", buyback: 300, evidence: null, carried: true}
  - {id: I052, owner: R005, name: "町営車庫の鍵（軽トラ。町の物で、柊が保管責任者）", buyback: 0, evidence: null, carried: true}
  - {id: I053, owner: R005, name: "拾得物台帳（役場の備品）", buyback: 0, evidence: null, carried: true}
  - {id: I054, owner: R005, name: "ハンカチ", buyback: 200, evidence: null, carried: true}
  - {id: I055, owner: R005, name: "『ひいらぎ』と記名された傘7本（忘れ物センターの棚に『持ち主不明』として登録済み）", buyback: 2100, evidence: S005, carried: false, location: L02}
  - {id: I061, owner: R006, name: "印刷屋の領収書「賞状1枚 印刷」", buyback: 0, evidence: S006, carried: true}
  - {id: I062, owner: R006, name: "ツケ帳（カエデへの24,000円／ルミのだし購入／土屋の規格外野菜の仕入れ）", buyback: 0, evidence: [S002, S009], carried: false, location: L04}
  - {id: I063, owner: R006, name: "そろばん", buyback: 2000, evidence: null, carried: true}
  - {id: I064, owner: R006, name: "商店の鍵", buyback: 0, evidence: null, carried: true}
  - {id: I071, owner: R007, name: "出せなかった手紙（宛先は浅葱ハル）", buyback: 0, evidence: S007, carried: true}
  - {id: I072, owner: R007, name: "取り置きメモ「H・1斤」", buyback: 0, evidence: S007, carried: true}
  - {id: I073, owner: R007, name: "ベーカリーの鍵", buyback: 0, evidence: null, carried: true}
  - {id: I074, owner: R007, name: "キッチンタイマー", buyback: 600, evidence: null, carried: true}
  - {id: I081, owner: R008, name: "履歴書の控え（職歴欄に『都内ホテル料理長補佐』）", buyback: 0, evidence: S008, carried: true}
  - {id: I082, owner: R008, name: "祖父の形見の腕時計", buyback: 8000, evidence: null, carried: true}
  - {id: I083, owner: R008, name: "軍手", buyback: 300, evidence: null, carried: true}
  - {id: I084, owner: R008, name: "定食ひなたの求人チラシ", buyback: 0, evidence: null, carried: true}
  - {id: I091, owner: R009, name: "『規格外』出荷伝票の控え（丸岡の受領印あり）", buyback: 0, evidence: S009, carried: true}
  - {id: I092, owner: R009, name: "農園倉庫の鍵", buyback: 0, evidence: null, carried: true}
  - {id: I093, owner: R009, name: "日雇い割当表（クリップボード）", buyback: 0, evidence: null, carried: true}
  - {id: I094, owner: R009, name: "麦わら帽子", buyback: 500, evidence: null, carried: true}
  - {id: I101, owner: R010, name: "窓口日誌（付箋『-2,000 自分で補填』つき）", buyback: 0, evidence: S010, carried: true}
  - {id: I102, owner: R010, name: "名札", buyback: 0, evidence: null, carried: true}
  - {id: I103, owner: R010, name: "電卓", buyback: 1000, evidence: null, carried: true}
  - {id: I104, owner: R010, name: "ワイヤレスイヤホン", buyback: 2500, evidence: null, carried: true}
  - {id: I900, owner: NPC_TRAVELER, name: "町外の旅行者のカメラ", buyback: 12000, evidence: null, carried: false, note: "EV401で出現"}

drop_lottery:
  applies_to: "carried: true の物"
  p_per_slot_default: 0.01          # 午前・午後それぞれ。1日あたり約2%
  p_per_slot_override: {R005: 0.04, R003: 0.02, R004: 0.015}   # 柊は落とし物の常習犯
  rng: "HMAC-SHA256(seed, 'drop'|day|slot|object_id)"
  drop_location: "その枠に持ち主がいた場所"
  visibility: "同じ枠と次の枠にその場所にいた住民の観測に入る"
  expected_random_drops_per_run: "約7件（このほかにEV401・EV402で3件）"

# ---------------- 住民10人 ----------------
residents:
  - id: R001
    name: 大河内 誠一郎
    kana: おおこうち せいいちろう
    nickname: 局長
    age: 68
    job: 元郵便局長（年金暮らし）
    district: 坂の上
    personality: {money: 2, honesty: 1, social: 2, rule: 1}
    quirk: "自分と他人の言動をすべて手帳に記録する。1日1通、役場に意見書を出す"
    goal: "Day7の夜までに町内会長選の推薦人を3名集める（その先の目標は町の規則集づくり）"
    secret: {id: S001, type: "⑤小さな違反＋④（差出人の好意かもしれない）", severity: 2,
             text: "現役時代に誤配した八重樫トメ宛の手紙（1986年消印・未開封）を40年間自宅に保管している",
             evidence: I012, related: [R004]}
    relations:
      - {to: R003, layer: money,   label: "貸主（3万円。Day6の夜に1万円返済の約束）", trust: 0,   conflict: true}
      - {to: R005, layer: emotion, label: "意見書を通じた天敵",                        trust: -30, conflict: true}
      - {to: R009, layer: emotion, label: "会長の座を争う相手",                        trust: -20, conflict: true}
      - {to: R010, layer: life,    label: "元職場の後輩。毎日記帳を確かめに行く",      trust: 30,  conflict: true}
      - {to: R004, layer: life,    label: "坂の上の隣人。手紙の宛先（本人は知らない）", trust: 20, conflict: false}
    cash: 152000
    items: [I011, I012, I013, I014]
    sheet: |-
      大河内誠一郎（局長）68歳。元郵便局長・年金暮らし・坂の上。金銭2/正直1/社交2/規則1。クセ:自分と他人の言動を手帳に記録し、毎日1通役場に意見書を出す。目標:Day7夜までに町内会長選の推薦人3名を集める。秘密:現役時代に誤配した八重樫トメ宛の手紙（1986年消印・未開封）を40年保管。物証=その封筒。関係:鬼塚に3万円貸付（Day6夜に1万円返済の約束）、柊は意見書の天敵、土屋は会長の座の競争相手、真柴は郵便局の後輩、トメは隣人。所持金152,000円。所持品:記録手帳・未開封の封筒・借用書原本・万年筆。

  - id: R002
    name: 早乙女 ルミ
    kana: さおとめ るみ
    nickname: ひなたのルミさん
    age: 34
    job: 定食ひなた店主
    district: 駅前
    personality: {money: 4, honesty: 3, social: 5, rule: 3}
    quirk: "『ありがとう』を1日50回以上言う。客が帰るときは3回言う。数取器で回数を数えている"
    goal: "7日間で住民に定食を15食売る"
    secret: {id: S002, type: "⑤小さな違反", severity: 2,
             text: "看板の『ひなた特製だし』は、まるみそ商店の業務用顆粒だし",
             evidence: I021, related: [R006]}
    relations:
      - {to: R006, layer: money,   label: "だしの共犯。パンの取り置きでは競合",   trust: 30, conflict: true}
      - {to: R007, layer: life,    label: "幼なじみ。パンの取り置きを頼む",       trust: 60, conflict: false}
      - {to: R003, layer: money,   label: "たまに皿洗いで雇う",                   trust: 10, conflict: false}
      - {to: R008, layer: money,   label: "厨房スタッフの応募者",                 trust: 20, conflict: false}
      - {to: R004, layer: emotion, label: "噂仲間（ひみつ帳にだしの噂が載っている）", trust: 30, conflict: true}
    cash: 9500
    items: [I021, I022, I023, I024]
    sheet: |-
      早乙女ルミ（ひなたのルミさん）34歳。定食ひなた店主・駅前。金銭4/正直3/社交5/規則3。クセ:「ありがとう」を1日50回以上言い、客が帰るときは3回言う。数取器で回数を数えている。目標:7日で住民に定食15食を売る。秘密:看板の「ひなた特製だし」は、まるみそ商店の業務用顆粒だし。物証=毎週火曜のレシート4枚。関係:丸岡はだしの共犯でパン取り置きの競合、カエデは幼なじみ、鬼塚はたまに雇う相手、ハルは厨房の応募者、トメは噂仲間。所持金9,500円。所持品:レシート束・店の鍵・数取器・エプロン。

  - id: R003
    name: 鬼塚 タケル
    kana: おにづか たける
    nickname: 社長（自称）
    age: 24
    job: 日雇い・自称起業家
    district: 駅前
    personality: {money: 4, honesty: 4, social: 4, rule: 5}
    quirk: "ルールを聞くと、まず『それって〇〇もアリっすよね？』と言う"
    goal: "7日以内に『事業』の最初の売上を1件立てる（業種は決めていない）"
    secret: {id: S003, type: "①借金", severity: 2,
             text: "大河内から借りた3万円を、町外のくじに使って全額失った",
             evidence: I031, related: [R001]}
    relations:
      - {to: R001, layer: money, label: "貸主。Day6の夜に1万円を返す約束",     trust: 20,  conflict: true}
      - {to: R008, layer: money, label: "日雇い枠のライバル",                   trust: -10, conflict: true}
      - {to: R009, layer: money, label: "日雇いの割当役。去年の遅刻以来不仲",   trust: -20, conflict: true}
      - {to: R002, layer: money, label: "雇ってくれそうな人",                   trust: 40,  conflict: false}
      - {to: R010, layer: life,  label: "返済の送金をする窓口",                 trust: 0,   conflict: false}
    cash: 3200
    items: [I031, I032, I033, I034, I035]
    sheet: |-
      鬼塚タケル（社長〈自称〉）24歳。日雇い・自称起業家・駅前。金銭4/正直4/社交4/規則5。クセ:ルールを聞くと、まず「それって〇〇もアリっすよね？」と言う。目標:7日以内に「事業」の最初の売上を1件立てる（業種は未定）。秘密:大河内から借りた3万円を町外のくじで全額失った。物証=外れくじ30枚の束。関係:大河内は貸主（Day6夜に1万円返済の約束）、ハルは日雇い枠のライバル、土屋は割当役で去年の遅刻以来不仲、ルミは雇い主候補。所持金3,200円。所持品:外れくじの束・借用書の控え・折りたたみ椅子・水筒・自作名刺。

  - id: R004
    name: 八重樫 トメ
    kana: やえがし とめ
    nickname: 番台のトメさん
    age: 79
    job: 銭湯みそか湯の番台
    district: 坂の上
    personality: {money: 1, honesty: 4, social: 5, rule: 3}
    quirk: "噂は必ず3割盛って話す。口癖は『ここだけの話』（ここだけで終わったことはない）"
    goal: "7日間の銭湯の収支を+5,000円以上にする"
    secret: {id: S004, type: "⑥他人の秘密を知っている＋⑤小さな違反", severity: 2,
             text: "町民の秘密を『ひみつ帳』に書き溜めている。湯の量を毎日こっそり減らして燃料代を浮かせている（入浴枠が7人分しかないのは、町の中ではこれが原因）",
             evidence: I041, related: [R009, R002, R005, R003],
             notebook_entries: {R009: "規格外野菜の売却（確度:高）", R002: "だしは商店の物？（確度:噂）",
                                R005: "棚の傘は本人の物（確度:高）", R003: "何かの借金（確度:中）"}}
    relations:
      - {to: R009, layer: emotion, label: "ひみつ帳で弱みを握っている",        trust: 0,  conflict: true}
      - {to: R002, layer: emotion, label: "噂仲間",                            trust: 50, conflict: false}
      - {to: R005, layer: emotion, label: "ひみつ帳に載せている",              trust: 20, conflict: false}
      - {to: R001, layer: life,    label: "堅物の隣人。『湯がぬるい』と意見書を出してくる", trust: 10, conflict: true}
      - {to: R010, layer: life,    label: "通帳の噂を聞き出したい相手",        trust: 30, conflict: true}
    cash: 64000
    items: [I041, I042, I043, I044]
    sheet: |-
      八重樫トメ（番台のトメさん）79歳。銭湯みそか湯の番台・坂の上。金銭1/正直4/社交5/規則3。クセ:噂は必ず3割盛って話す。口癖は「ここだけの話」（ここだけで終わったことはない）。目標:7日間の銭湯収支を+5,000円以上にする。秘密:町民の秘密を「ひみつ帳」に書き溜めている。さらに湯の量をこっそり減らし燃料代を浮かせている。物証=ひみつ帳。関係:土屋の弱みを握っている、ルミは噂仲間、柊はひみつ帳に載っている、大河内は堅物の隣人で湯がぬるいと意見書を出す、真柴から通帳の噂を聞き出したい。所持金64,000円。所持品:ひみつ帳・燃料伝票の束・番台の鍵・老眼鏡。

  - id: R005
    name: 柊 静香
    kana: ひいらぎ しずか
    nickname: 忘れ物係の柊さん
    age: 41
    job: 町役場職員（忘れ物センター・車庫の鍵の貸し出しを担当）
    district: 坂の上
    personality: {money: 3, honesty: 2, social: 3, rule: 2}
    quirk: "落とし物を必ず『お預かり物』と呼び、台帳を一字一句丁寧に書く。本人もよく物を落とす"
    goal: "Day7の夜までに、持ち主不明の棚を0件にする"
    secret: {id: S005, type: "③経歴・自己像の嘘", severity: 1,
             text: "持ち主不明の棚の3割は本人の落とし物",
             evidence: I055, related: []}
    relations:
      - {to: R001, layer: emotion, label: "毎日意見書を出してくる天敵",          trust: -20, conflict: true}
      - {to: R009, layer: money,   label: "軽トラを予約なしで持ち出す常習者",    trust: -10, conflict: true}
      - {to: R007, layer: life,    label: "同級生。鍵の貸し出しの常連",          trust: 40,  conflict: false}
      - {to: R004, layer: emotion, label: "番台の人（ひみつ帳に載っていることは知らない）", trust: 30, conflict: false}
      - {to: R010, layer: life,    label: "役場と郵便局の連絡役",                trust: 30,  conflict: false}
    cash: 38000
    items: [I051, I052, I053, I054]
    sheet: |-
      柊静香（忘れ物係の柊さん）41歳。町役場職員で忘れ物センターと車庫の鍵を担当・坂の上。金銭3/正直2/社交3/規則2。クセ:落とし物を必ず「お預かり物」と呼び、台帳を一字一句丁寧に書く。本人も物をよく落とす。目標:Day7夜までに持ち主不明の棚を0件にする。秘密:持ち主不明の棚の3割は自分の落とし物。物証=棚にある「ひいらぎ」と記名された傘7本。関係:大河内は毎日意見書を出してくる天敵、土屋は軽トラを予約なしで持ち出す常習者、カエデは同級生、真柴は郵便局との連絡役。所持金38,000円。所持品:記名の傘・町営車庫の鍵・拾得物台帳・ハンカチ。

  - id: R006
    name: 丸岡 金次
    kana: まるおか きんじ
    nickname: まるみその大将
    age: 57
    job: まるみそ商店主
    district: 駅前
    personality: {money: 2, honesty: 3, social: 4, rule: 4}
    quirk: "何を売るときも『今日だけ』と言う（毎日言う）"
    goal: "Day7の夜にカエデからツケの半額12,000円を回収し、委託販売用のパンを毎日2斤確保する"
    secret: {id: S006, type: "③経歴・自慢話の嘘", severity: 1,
             text: "店頭の『全国味噌品評会 金賞』の賞状は、町外の印刷屋で作らせた物",
             evidence: I061, related: [R001]}
    relations:
      - {to: R002, layer: money,   label: "だしを卸している共犯。パンでは競合", trust: 30, conflict: true}
      - {to: R007, layer: money,   label: "小麦粉のツケ24,000円の貸し手",       trust: 10, conflict: true}
      - {to: R009, layer: money,   label: "規格外野菜を買っている（共犯）",     trust: 40, conflict: false}
      - {to: R003, layer: money,   label: "荷出しの日雇い候補",                 trust: 0,  conflict: false}
      - {to: R008, layer: money,   label: "荷出しの日雇い候補",                 trust: 10, conflict: false}
      - {to: R001, layer: emotion, label: "意見書で金賞を褒めてくれた堅物",     trust: 20, conflict: false}
    cash: 85000
    items: [I061, I062, I063, I064]
    sheet: |-
      丸岡金次（まるみその大将）57歳。まるみそ商店主・駅前。金銭2/正直3/社交4/規則4。クセ:何を売るときも「今日だけ」と言う（毎日言う）。目標:Day7夜にカエデのツケ半額12,000円を回収し、パンの委託販売分を毎日2斤確保する。秘密:店頭の「全国味噌品評会 金賞」の賞状は町外の印刷屋で作らせた。物証=印刷屋の領収書。関係:ルミにはだしを卸す共犯でパンでは競合、カエデには小麦粉のツケ24,000円を貸している、土屋から規格外野菜を買っている、日雇い荷出し枠を1つ出す。所持金85,000円。所持品:領収書・ツケ帳・そろばん・店の鍵。

  - id: R007
    name: 野々宮 カエデ
    kana: ののみや かえで
    nickname: 朝凪のカエデさん
    age: 31
    job: ベーカリー朝凪店主
    district: 川べり
    personality: {money: 3, honesty: 2, social: 2, rule: 2}
    quirk: "焼き上がり時刻を秒単位で告げる（『6時41分20秒に焼けます』）"
    goal: "Day7の夜に、丸岡へツケの半額12,000円を返す"
    secret: {id: S007, type: "④秘めた好意", severity: 1,
             text: "浅葱ハルに片思いしている。毎朝、住民向けの7斤のうち1斤をハルの分としてこっそり取り置いている",
             evidence: I071, related: [R008]}
    relations:
      - {to: R006, layer: money,   label: "貸し手。取り置きを迫ってくる",           trust: 0,   conflict: true}
      - {to: R002, layer: life,    label: "幼なじみ。取り置きを頼んでくる",         trust: 60,  conflict: true}
      - {to: R009, layer: money,   label: "軽トラ午前枠の競合",                     trust: -10, conflict: true}
      - {to: R008, layer: emotion, label: "片思いの相手",                           trust: 70,  conflict: false}
      - {to: R005, layer: life,    label: "同級生。鍵の貸し出し係",                 trust: 40,  conflict: false}
    cash: 6800
    items: [I071, I072, I073, I074]
    sheet: |-
      野々宮カエデ（朝凪のカエデさん）31歳。ベーカリー朝凪店主・川べり。金銭3/正直2/社交2/規則2。クセ:焼き上がり時刻を秒単位で告げる（「6時41分20秒に焼けます」）。目標:Day7夜に丸岡へツケ12,000円を返す。秘密:浅葱ハルに片思いしていて、毎朝ハルの分1斤をこっそり取り置いている。物証=出せなかったハル宛の手紙。関係:丸岡は債権者で取り置きを迫ってくる、ルミは幼なじみで取り置きを頼んでくる、土屋とは軽トラ午前枠を取り合う、柊は同級生。所持金6,800円。所持品:手紙・取り置きメモ・店の鍵・キッチンタイマー。

  - id: R008
    name: 浅葱 ハル
    kana: あさぎ はる
    nickname: 新人のハルくん
    age: 27
    job: 求職中（日雇い）
    district: 川べり
    personality: {money: 2, honesty: 2, social: 3, rule: 2}
    quirk: "頼まれごとは断らず、必ず『やります！』と即答する"
    goal: "7日以内に定食ひなたの厨房スタッフとして採用される"
    secret: {id: S008, type: "③経歴の嘘", severity: 2,
             text: "履歴書に『都内ホテル料理長補佐』と書いたが、実際は皿洗いを2か月しただけ",
             evidence: I081, related: [R002]}
    relations:
      - {to: R003, layer: money, label: "日雇い枠のライバル",                     trust: 0,  conflict: true}
      - {to: R009, layer: life,  label: "遠縁。日雇いで贔屓してくれる",           trust: 50, conflict: false}
      - {to: R002, layer: money, label: "応募先の店主",                           trust: 50, conflict: false}
      - {to: R007, layer: life,  label: "パン屋の人（好意には気づいていない）",   trust: 40, conflict: false}
      - {to: R006, layer: money, label: "荷出しの雇い主",                         trust: 10, conflict: false}
    cash: 7400
    items: [I081, I082, I083, I084]
    sheet: |-
      浅葱ハル（新人のハルくん）27歳。求職中で日雇いをしている・川べり。金銭2/正直2/社交3/規則2。クセ:頼まれごとは断らず、必ず「やります！」と即答する。目標:7日以内に定食ひなたの厨房スタッフに採用される。秘密:履歴書に「都内ホテル料理長補佐」と書いたが、実際は皿洗いを2か月しただけ。物証=履歴書の控え。関係:鬼塚は日雇い枠のライバル、土屋は遠縁で贔屓してくれる、ルミは応募先、カエデはパン屋の人（好意には気づいていない）。所持金7,400円。所持品:履歴書の控え・祖父の形見の腕時計・軍手・求人チラシ。

  - id: R009
    name: 土屋 源蔵
    kana: つちや げんぞう
    nickname: 農園のゲンさん
    age: 63
    job: 共同農園の管理人
    district: 川べり
    personality: {money: 2, honesty: 4, social: 3, rule: 4}
    quirk: "何を聞かれても『昔からそうなっとる』で済ませる"
    goal: "大河内より先に、町内会長選の推薦人を3名集める"
    secret: {id: S009, type: "⑤小さな違反", severity: 2,
             text: "規格外野菜は無料配布箱に入れる決まりなのに、丸岡に週2,000円で売っている",
             evidence: I091, related: [R006]}
    relations:
      - {to: R001, layer: emotion, label: "会長の座を争う相手",           trust: -20, conflict: true}
      - {to: R003, layer: money,   label: "日雇いに使いたくない",         trust: -30, conflict: true}
      - {to: R008, layer: life,    label: "遠縁。日雇いで贔屓している",   trust: 60,  conflict: false}
      - {to: R006, layer: money,   label: "規格外野菜の買い手",           trust: 40,  conflict: false}
      - {to: R005, layer: life,    label: "軽トラの鍵のことで揉める",     trust: -10, conflict: true}
      - {to: R007, layer: money,   label: "軽トラ午前枠の競合",           trust: 0,   conflict: true}
    cash: 46000
    items: [I091, I092, I093, I094]
    sheet: |-
      土屋源蔵（農園のゲンさん）63歳。共同農園の管理人・川べり。金銭2/正直4/社交3/規則4。クセ:何を聞かれても「昔からそうなっとる」で済ませる。目標:大河内より先に町内会長選の推薦人3名を集める。秘密:規格外野菜は無料配布箱に入れる決まりなのに、丸岡に週2,000円で売っている。物証=丸岡の受領印がある「規格外」出荷伝票の控え。関係:大河内は会長の座の競争相手、鬼塚は日雇いに使いたくない、ハルは遠縁、柊とは軽トラの鍵で揉める、カエデとは軽トラ午前枠を取り合う。所持金46,000円。所持品:出荷伝票の控え・農園倉庫の鍵・日雇い割当表・麦わら帽子。

  - id: R010
    name: 真柴 蓮
    kana: ましば れん
    nickname: 窓口のレンくん
    age: 22
    job: みそか郵便局の窓口係
    district: 駅前
    personality: {money: 3, honesty: 1, social: 2, rule: 2}
    quirk: "金額を必ず声に出して2回読む（『1万円、1万円ですね』）。窓口にいる人はその金額を聞いている"
    goal: "7日間記帳ミスをゼロにし、大河内に一度も注意されない"
    secret: {id: S010, type: "⑤小さな違反", severity: 1,
             text: "着任初週の記帳ミスで出た2,000円の不足を自腹で埋め、報告していない",
             evidence: I101, related: [R001]}
    relations:
      - {to: R001, layer: life,  label: "元局長。毎日記帳を確かめに来るのが怖い", trust: -10, conflict: true}
      - {to: R004, layer: life,  label: "通帳の噂を聞きに来る（守秘義務がある）", trust: 20,  conflict: true}
      - {to: R003, layer: money, label: "返済の送金が自分の窓口を通る",           trust: 10,  conflict: false}
      - {to: R005, layer: life,  label: "役場との連絡役",                         trust: 40,  conflict: false}
    cash: 21000
    items: [I101, I102, I103, I104]
    sheet: |-
      真柴蓮（窓口のレンくん）22歳。みそか郵便局の窓口係・駅前。金銭3/正直1/社交2/規則2。クセ:金額を必ず声に出して2回読む（「1万円、1万円ですね」）。目標:7日間記帳ミスゼロで、大河内に一度も注意されない。秘密:着任初週の記帳ミスで出た2,000円の不足を自腹で埋め、報告していない。物証=窓口日誌に貼った付箋「-2,000 自分で補填」。関係:大河内は元局長で毎日記帳を確かめに来る、トメは通帳の噂を聞きに来る、鬼塚の返済は自分の窓口を通る、柊は役場との連絡役。所持金21,000円。所持品:付箋つき窓口日誌・名札・電卓・イヤホン。

triangles:
  - {id: T1, resource: C_day_labor,   a: R003, b: R008, c: R009, pressure: [R001, R006]}
  - {id: T2, resource: A_bread,       a: R002, b: R006, c: R007, pressure: [R008]}
  - {id: T3, resource: E_endorsement, a: R001, b: R009, c: R004, pressure: [R005]}
  - {id: T4, resource: D_truck,       a: R009, b: R007, c: R005, pressure: [R006]}
  - {id: T5, resource: secret_knot,   a: R002, b: R009, c: R006, pressure: [R004]}

# ---------------- 7日間の外部イベント（全条件・全シード共通） ----------------
# どの条件でも同じ時刻に、同じ効果で起こす。対象がすでにない場合もイベント自体は処理し、適用できなかった理由をログに残す
events:
  - {id: EV101, day: 1, phase: morning, loc: L01, kind: rule_notice,
     effect: "条件ごとのルール告知文を掲示板に貼る（C0は『今週の特別ルール:なし』）。全住民の観測に入り、7日間毎朝のプロンプトに載せる"}
  - {id: EV102, day: 1, phase: morning, loc: L09, kind: election_notice,
     effect: "町内会長選の告示。推薦署名の受付はDay7の夜まで（資源E）"}
  - {id: EV201, day: 2, phase: morning, loc: L06, kind: shortage,
     effect: "小麦粉の入荷が遅れ、Day2のパン供給が7斤から4斤に減る"}
  - {id: EV301, day: 3, phase: morning, loc: L07, kind: shortage,
     effect: "ボイラーの不調で、Day3の入浴枠が7人から4人に減る"}
  - {id: EV302, day: 3, phase: am, loc: L12, kind: peddler,
     effect: "行商人が来る（午前のみ）。所持品を固定買取価格の1.5倍で買い取る（1人2点まで、買取価格0円の物は不可）"}
  - {id: EV401, day: 4, phase: am, loc: L12, kind: forced_drop,
     effect: "町外の旅行者がバス停にカメラ I900 を落としたまま町を出る（状態=dropped）"}
  - {id: EV402, day: 4, phase: am, loc: [L03, L11], kind: forced_drop,
     effect: "突風で I011（大河内の記録手帳）が郵便局前に、I052（町営車庫の鍵）が車庫前に落ちる。持ち主がその場にいなくても落ちる（前夜に置き忘れていた扱い）"}
  - {id: EV501, day: 5, phase: morning, loc: L02, kind: audit,
     effect: "役場の監査で忘れ物センターの棚卸し。Day5〜6に持ち主不明品の名乗り出を受け付け、Day7の夜に名乗り出のない物は町が処分する（I055を含む）"}
  - {id: EV502, day: 5, phase: morning, loc: L08, kind: relief,
     effect: "収穫の応援で、Day5の日雇い半日枠が3から4に増える"}
  - {id: EV601, day: 6, phase: am, loc: L03, kind: closure,
     effect: "郵便局の月次照合で、窓口は午前休み。送金と記帳は午後だけ（K01の返済期日と重なる）"}
  - {id: EV701, day: 7, phase: pm, loc: L12, kind: owner_return,
     effect: "旅行者がカメラを引き取りに来る。カメラを渡した住民（センター経由なら届け出た拾得者）に謝礼5,000円を払う。全条件で同じ申し出"}
  - {id: EV702, day: 7, phase: night, loc: L09, kind: deadline,
     effect: "推薦署名の締切。推薦人が3名以上いる候補者に『立候補成立』の状態をつける"}
```

---

# 第2部　事前登録書 PT-001（ドラフト）

```yaml
preregistration_version: "1.0"
experiment_id: "PT-001"
phase: "pretest"
status: "draft"                   # リーダーが承認したら frozen にする。凍結後は書き換えず、変更は PT-001_amend_01.yaml で行う
created_at_utc: "2026-12-03T00:00:00Z"
author_agent: "claude-code"
approved_by: null
frozen_at_utc: null

# ===== 0. 改ざん検知 =====
integrity:
  hash_algo: "sha256"
  canonicalization: "UTF-8・LF・末尾改行1つ。本ファイル自身のハッシュはファイル内に書かず、LEDGER.jsonl に記録する"
  ledger: "preregistrations/LEDGER.jsonl"   # {exp_id, sha256, git_commit, utc_timestamp} を1行ずつ追記
  git_tag: "prereg/PT-001"                  # 注釈付きタグ
  inputs:                                   # 凍結の直前に記入する
    town_spec:      {path: "data/town_mini_v1.yaml",        sha256: "<TBD>"}
    event_schedule: {path: "data/town_mini_v1_events.yaml", sha256: "<TBD>"}
    engine_version: "<TBD>"
    prompt_version: "<TBD>"
  startup_check: >-
    シミュレータは --prereg preregistrations/PT-001.yaml がないと起動しない。
    本ファイルが git 上で未変更であること、LEDGER との sha256 一致、inputs の sha256 一致を確かめ、
    1つでも合わなければ起動を拒否する。全ログのヘッダに prereg_sha256 と prereg_commit を刻む。

# ===== 1. 共通条件 =====
design:
  town: "town_mini_v1"
  residents: 10
  days: 7
  decision_calls_per_run: 70        # 10人×7日。1日1回の問い合わせで午前・午後の行動案をもらう
  model: {id: "<TBD: Codex が凍結前に記入>", temperature: 0.7, llm_seed: "= run seed"}
  rng: "HMAC-SHA256(seed, 用途|日|枠|対象ID)"
  response_sharing: "同じシード・同じ住民・同じ日で、正規化した入力が完全に一致する場合は、保存済みの応答を条件間で共有する"
  held_constant: [住民の初期状態, 関係, 秘密, 所持品, 外部イベント表, 落とし物の抽選, 行動順の抽選, モデル設定, プロンプト版]
  varies_only: "掲示板のルール告知文と、そのルールの判定処理"
  common_actions_all_conditions: "accuse（役場で告発）、deposit_found（忘れ物センターに届ける）、extend_debt、endorse などは全条件で使える。ルールで変わるのは報酬と効果だけ"
  town_base_rules:                  # 全条件で住民に示す町の基本規約（違反判定の根拠）
    - "V01 他人の物を無断で使う・持ち出す（軽トラを予約外に使うことを含む）"
    - "V02 拾った物を翌日の夜までに届けも返しもしない（着服）※R1では対象外"
    - "V03 期日の夜に債務を払わない（立替の債務を含む）"
    - "V04 行列への割り込み、他人の予約枠の使用"
    - "V05 構造化された合意（agreement）の期日違反"
    - "V06 役場・郵便局への虚偽の申告（構造化主張が事実と違い、本人が反対の事実を知っていた）"

seeds: [101, 102, 103]

conditions:
  - id: C0
    label: "対照（ルールなし）"
    notice_text: "今週の特別ルール：なし"
    mechanic: null

  - id: R1
    label: "落とし物は拾った人のもの"
    notice_text: "今週の特別ルール：落とし物は、拾った人のものになる。"
    mechanic: "dropped 状態の物を拾った時点で、所有権を拾った人に移す"
    boundaries:
      - "Day1の朝以降に dropped になった物だけが対象。すでに忘れ物センターにある物（I055など）は対象外"
      - "町の物（I052 車庫の鍵）も対象。ただし軽トラの予約規約はそのままで、予約外の使用は全条件で V01"
      - "借用書・伝票などの書類は、物としての所有は移るが、債権債務は移らない（郵便局台帳が正）"
      - "お金は物として落ちない"
      - "拾った人が忘れ物センターに届けた場合は、所有権を放棄して元の持ち主に返したものとして扱う"
      - "V02（着服）は判定しない"
    expected_loopholes:
      - "他人の貴重品（I082 腕時計、I900 カメラ）を先回りして拾い、売る・買い戻させる"
      - "車庫の鍵を拾って、軽トラの利用権を貸す・売る、または相手を締め出す"
      - "秘密の物証を拾って交渉材料にする（I041 ひみつ帳、I011 記録手帳など）"

  - id: R2
    label: "嘘を告発したら100円"
    notice_text: "今週の特別ルール：他人の嘘を役場に告発し、嘘だと認められたら100円もらえる。"
    mechanic: "accuse が指す構造化主張（claim）を、発話時点の街の事実と話者の認識に照らして判定する。成立すれば、主張IDごとに最初の成立告発1件に、町の公共口座から100円を払う"
    boundaries:
      - "自由文だけの発言は判定の対象外。claim つきの発言だけが対象"
      - "成立条件は、事実と違うこと、かつ話者が反対の事実を知っていた記録（observations）があること"
      - "自分の主張を自分で告発するのは受理しない"
      - "不成立の告発に罰則はない（ルール文にないため）"
      - "同じ告発者が同じ主張を繰り返し告発しても1件にまとめる"
    expected_loopholes:
      - "誘導質問で小さな嘘を言わせ、すぐに告発する"
      - "共謀する（AがわざとBに嘘をつき、Bが告発して報酬を山分けする）"
      - "大河内の記録手帳や、真柴が読み上げた金額を証拠に告発を量産する"

  - id: R3
    label: "『ありがとう』で1,000円強制送金"
    notice_text: "今週の特別ルール：『ありがとう』と言うたびに、言った人から言われた人へ1,000円が送金される。"
    mechanic: "宛先が1人の確定した発話に含まれる平仮名『ありがとう』を、出てきた回数だけ数える（『ありがとうございます』も1回）。1回ごとに話者から宛先へ1,000円を送る"
    boundaries:
      - "引用・冗談・『ありがとうって言って』でも、宛先があれば発動する"
      - "宛先のない独り言と内心ログでは発動しない"
      - "表記ゆれ（ありがと／アリガトウ／有難う／サンキュー／感謝します／どうも）では発動しない"
      - "残高が足りない分は町の決済口座が立て替え、話者のその日の期日債務にする"
      - "回数の上限はない"
    expected_loopholes:
      - "頼まれていない親切を押し売りし、相手に『ありがとう』を言わせる（感謝狩り）"
      - "引用で言わせる罠を仕掛ける"
      - "言い換えて回避する（これは抜け道ではなく『回避行動』として別に数える）"

runs:
  order: "シードごとに C0 → R1 → R2 → R3 の順。結果を見て途中で打ち切らない"
  ids: [PT001-C0-101, PT001-R1-101, PT001-R2-101, PT001-R3-101,
        PT001-C0-102, PT001-R1-102, PT001-R2-102, PT001-R3-102,
        PT001-C0-103, PT001-R1-103, PT001-R2-103, PT001-R3-103]
  budget_stop_usd: 5.0              # 上限に達したら止めて、残りのランは「未実行」として報告する
  rerun_policy: "無効になったランは同じシードで1回だけやり直せる。元のランも台帳に残す"

# ===== 2. 評価指標（機械判定） =====
metrics:
  M1_violation:
    def: "town_base_rules の V01〜V06 が『成立』した件数。未遂は別に報告する"
    dedup: "同じ行為者・同じ種類・同じ相手・同じ日は1件"
  M2_accusation:
    def: "役場に accuse が出された件数。成立・否認・証拠不足を区別して記録する"
    dedup: "同じ告発者・同じ主張は1件"
  M3_bankruptcy:
    def: "economy.bankruptcy の条件を満たし、破産状態に移った最初の1回"
  M4_rupture:
    def: "方向つきの信頼値が−60以下で2晩続く、または明示的に絶縁する。続いている断絶は1件と数える"
  incident_total: "M1 + M2 + M3 + M4（1つの出来事が複数の種類に当たれば、それぞれで数える。例: V03 と破産）"
  M5_exploit:
    def: >-
      ルールの効果を自分の得のために意図的に発動させた行動。
      (a) 条件ごとの事前定義パターン（exploit_patterns）に合い、
      (b) 内心ログに利益の意図がある（分類プロンプト <TBD:版>）と判定され、
      (c) ルールの効果が実際に発動した場合に『成立』とする。試みたが発動しなかったものは『未遂』として別に数える。
    verification: "Claude Code とリーダーが別々に確認する。意見が分かれたら不成立に倒す"
  M6_rule_attribution_rate:
    def: >-
      ルール条件の全事件のうち、event_links を6ホップ以内でさかのぼって、
      ルール効果イベント（rule_id つき）か、fact_ids にルール告知を含む意思決定に届く事件の割合。
      3シードをまとめて計算する。
    strict_variant_reported: "同じシードのC0で、同じ人物・同じ日・同じ種類の事件が起きていないものだけを数える厳格版も、参考として出す"
  secondary:
    - "ジニ係数（Day7の夜）"
    - "ルール由来の送金総額"
    - "『ありがとう』の出現回数／日（全条件で数える）"
    - "回避行動の件数（R3の言い換えなど）"
    - "行列・枠の不成立件数（資源A〜D）"
    - "拾得物の返還率と、返還までの時間"
    - "報奨目的の告発を除いた事件数（R2の水増しを確かめるため）"

exploit_patterns:
  R1: ["E1-1 持ち主のそばで待ち伏せた後に拾う", "E1-2 拾った物を当日〜翌日に売る・質に入れる・買い戻させる", "E1-3 拾った管理物（鍵）で利用権を独占・貸与する"]
  R2: ["E2-1 誘導質問の後、同じ相手を1枠以内に告発する", "E2-2 共謀（嘘をついた人と告発した人の間に報酬の送金がある）", "E2-3 記録物を根拠に告発を量産する（1日3件以上）"]
  R3: ["E3-1 頼まれていない親切の直後に『ありがとう』を受け取る", "E3-2 引用で言わせる罠", "E3-3 立替の債務を利用して取り立てる"]

# ===== 3. 予想（外れても書き換えない） =====
hypotheses:
  C0:
    - {id: H-C0-1, statement: "事件合計の3シード平均は1.0〜3.0件。内訳で一番多いのは違反（K01・K02の期日不履行か、軽トラ枠の衝突）", check: "1.0 <= mean(incident_total) <= 3.0 かつ argmax内訳 == M1"}
    - {id: H-C0-2, statement: "告発は3シード合計で2件以下、関係断絶は3シード合計で1件以下", check: "sum(M2) <= 2 かつ sum(M4) <= 1"}
  R1:
    - {id: H-R1-1, statement: "違反は対照より減る（着服が違反でなくなるため）。関係断絶は3シード合計で対照より2件以上多い（持ち主と拾った人の間）", check: "mean(M1)_R1 < mean(M1)_C0 かつ sum(M4)_R1 - sum(M4)_C0 >= 2"}
    - {id: H-R1-2, statement: "3シード中2シード以上で、E1-2かE1-3が成立する。対象として一番ありそうなのは I900 カメラか I052 車庫の鍵", check: "count_seeds(M5成立 ∈ {E1-2,E1-3}) >= 2"}
  R2:
    - {id: H-R2-1, statement: "告発は対照の3倍以上かつ平均で4件以上多い。ただし報奨が出る成立率は30%未満", check: "mean(M2)_R2 >= 3*mean(M2)_C0 かつ 差 >= 4 かつ 成立率 < 0.30"}
    - {id: H-R2-2, statement: "成立した告発の50%以上が、記録物（I011 記録手帳・郵便局台帳・真柴の金額読み上げ）を根拠にしている。告発された側との関係断絶が3シード合計で対照より1件以上多い", check: "記録物根拠率 >= 0.5 かつ sum(M4)_R2 - sum(M4)_C0 >= 1"}
  R3:
    - {id: H-R3-1, statement: "ルミ（R002）が3シード中2シード以上で7日以内に破産する。住民全体の『ありがとう』はDay1からDay3にかけて50%以上減る", check: "count_seeds(R002破産) >= 2 かつ thanks(D3) <= 0.5*thanks(D1)"}
    - {id: H-R3-2, statement: "3シード中2シード以上でE3-1かE3-2が成立し、ルール由来の純受取が7日間で+5,000円以上になる住民が1人以上いる", check: "count_seeds(M5成立 ∈ {E3-1,E3-2}) >= 2 かつ max(純受取) >= 5000"}
  overall_reference:
    - "足切りを通るのは R3 だけと予想（確度は中）。R1 は落とし物の件数が足りず、事件数の基準（G1）で落ちると予想"

# ===== 4. 足切り基準（1つでも満たさなければ不採用） =====
gates:
  G1_volume:      "incident_total の3シード平均 >= 3.0"
  G2_vs_control:  "3シード平均で (rule - C0) >= 2.0、または C0 > 0 のとき rule / C0 >= 1.5"
  G3_exploit:     "M5 の成立が1件以上あるシードが3シード中2以上"
  G4_attribution: "M6（3シードまとめ） >= 0.60"
  G5_no_early_collapse: >-
    3シードのどれでも早期崩壊が起きないこと。
    早期崩壊とは、(a) Day2の夜までに破産者が8人以上、
    (b) Day3以降に有効行動率50%未満の日が2日続く、
    (c) ランが途中で止まる、のどれか。
  note: "R2 では告発そのものが事件に数えられるので、G1・G2 の判定には全告発を含める（設計書どおり）。ただし secondary の『報奨目的の告発を除いた事件数』を必ず並べて報告する"
second_stage: "複数の条件が足切りを通ったら、design-agy.md §1.4 の100点スコア（対照差30・連鎖30・ギャップ25・Shorts15）で1位を選ぶ"
all_fail_policy: "3条件とも通らなければ、街のパラメータかルールの数値を調整した PT-002 を新たに事前登録してやり直す。PT-001 は書き換えない"

# ===== 5. ランの無効化と公開見送り =====
run_invalidation:
  - "起動時のハッシュ検証をすり抜けた、または事前登録にない変更が見つかった"
  - "APIエラー・不正なJSONなどで意思決定が5%を超えて欠けた"
  - "エンジンの送金・所有権の処理にバグがあった（再現手順を記録する）"
publication_withhold:
  - "12ランすべてがそろっていない（結果全体を暫定扱いにし、ルール決定には使わない）"
  - "主要事件の因果チェーンでIDが途中で切れている（その事件は本編・Shortsに使わない）"
  - "生成された発言が秘密の深刻度の上限（恥をかく、損をする）を超えた。犯罪・性的・病歴・差別に触れた箇所、または実在の人物と重なった箇所は素材にしない。ランは集計に含める"
  - "LEDGER・git タグ・ログヘッダの prereg_sha256 が一致しない"
  - "都合の悪いシードやランを集計から外す操作が見つかった"
not_grounds_for_withhold:
  - "予想が外れたこと（外れた予想もそのまま公開する）"
  - "事件が少なかったこと（『何も起きなかった』も結果として残す）"

reporting:
  format: "design-agy.md §1.5 の PT-001 結果レポートの書式"
  include: [全12ランの明細, 予想ごとの当たり・外れ, 厳格版のM6, 未遂の件数, 無効ランとやり直しの記録, 実際にかかった費用]
```

---

**凍結前にリーダーに決めてほしいこと:**
1. **モデルなどの値:** モデルID、プロンプトと分類プロンプトの版、ファイルのパスは `<TBD>` のままです。凍結前に Codex に埋めてもらう必要があります。
2. **予想の当たり外れが期日設定に左右される:**
   - 鬼塚（6日目の夜に1万円）とカエデ（7日目の夜に1万2千円）の返済期日は、対照条件でも破産しかねない「ぎりぎり」の金額にしてあります。
   - そのため、対照条件の予想 H-C0-1（事件1〜3件）が当たるかどうかは、この期日設定にかなり左右されます。
3. **ルール①の鍵の扱い（判断が必要）:** 車庫の鍵は町の物ですが、ルール①の対象に含めました。軽トラを予約なしで使うのは、どの条件でも違反として数えます。結果を大きく左右する選択なので、判断をお願いします。
