SceneLab
=========================
日本語で相談しながら画像生成・編集。LLMとComfyUIをつなぐローカルアプリ。

SceneLab自体は自分のPCで動き、ブラウザーで操作します。

フォルダー構成:
SceneLab/
  README.md      概要・はじめ方
  LICENSE        本体のMITライセンス
  Start-SceneLab.bat  起動用（ダブルクリック）
  app/           本体・詳細説明書・外部ライセンス（更新時に置き換え）
  data/          設定・画像・キャラクター・探索・ひらめき（保持）

README.txtなどの説明書はappフォルダー内にあります。
通常は起動ファイルだけを使い、設定と作品の操作はブラウザーで行います。
appフォルダーは削除・分割せず、Start-SceneLab.batとセットで保持してください。
画像生成は別途起動したComfyUIが担当し、プロンプト作成は接続先のLLMが担当します。
LLMはローカルサーバーとクラウドAPIのどちらも利用できます。

1. 用意するもの
---------------
・WindowsとPython。開発時の確認環境はPython 3.12です。
  Start-SceneLab.batが使う「python」コマンドを実行できるようにしてください。
・ブラウザー。
・使う画像モデルと必要なノードが導入されたComfyUI。
・ローカルLLM（Ollama、LM Studio、Strataなど）またはOpenAI互換API対応のクラウドサービス。

SceneLab本体はPython標準ライブラリのみを使用し、追加のpipインストールは不要です。
ComfyUI・LLMサーバー・モデルの準備はそれぞれ別途必要です。
モデルは同梱していません。GPU/VRAM/RAMの必要量は利用モデル・画像サイズ等に依存します。
APIキーの保存にはWindowsのDPAPIを使用します。

2. 最初の起動
-------------
(1) ComfyUIを起動します。
(2) ローカルLLMを使う場合は、そのサーバーとモデルを起動します。
    クラウドLLMを使う場合は、API URL・モデルID・必要なAPIキーを用意します。
(3) Setup.bat を実行してください。
    必要なPythonパッケージをインストールし、確認後にH3 Skillとガイドをダウンロードします。
(4) SceneLab直下の Start-SceneLab.bat を実行します。
(5) 自動で開くブラウザーから「設定」を開きます。
    開かない場合は起動時に表示されるコンソールウィンドウのURLを開いてください。
    通常は http://127.0.0.1:8765/ です。使用中なら8774までの別ポートを使います。
(6) LLMとComfyUIの接続先を設定し、「設定 → 画像モデル」で使用する画像モデルを確認します。
(7) 最初は画像1枚・短いテーマで動作を確認してください。

終了時はSceneLabのコンソールウィンドウを閉じてください。
SceneLabは127.0.0.1で待ち受けます。インターネットへの公開用サーバーではありません。

3. LLMの接続設定
----------------
「設定 → LLMの接続先」でAPI URLとモデルIDを指定します。
URLは通常 /v1 までを指定し、/chat/completions は付けません。
初期URLは http://127.0.0.1:11434/v1、モデルIDは空欄です。

接続例（実際のポート・URLは各サーバー側の表示を優先）:
・Ollama:    http://127.0.0.1:11434/v1
・LM Studio: http://127.0.0.1:1234/v1
・Strata:    http://127.0.0.1:8080/v1
・クラウド: サービスが案内するOpenAI互換APIのベースURL

「LLMのモデル一覧を取得」から選択するか、モデルIDを手入力します。
一覧を取得できても、すべてのモデルがSceneLabの要求するJSONを返せる保証はありません。
設定は自動保存されます。APIキーはHTTPS接続先ごとにWindowsで暗号化して保存します。
別PC・別Windowsユーザーへキー設定をコピーする運用には対応しません。
クラウド利用時は会話・テーマ・材料・キャラクターのメモ等のLLM入力が接続先へ送信されます。

4. ComfyUIの接続とモデル配置
---------------------------
「設定 → ComfyUIの接続先」の初期URLは http://127.0.0.1:8188 です。
「ComfyUIに接続・一覧を更新」でノードとモデルの一覧を取得します。
「設定 → 画像モデル」で使いたいファイルを指定し、必要ファイルとノードの状態を確認してください。
全部のモデルを導入する必要はありません。使用するモデル分を用意します。

標準の配置先:
・checkpoint:   ComfyUI/models/checkpoints/
・diffusion:    ComfyUI/models/diffusion_models/
・text_encoder: ComfyUI/models/text_encoders/
・vae:          ComfyUI/models/vae/
別のモデル検索パスを設定している場合は、ComfyUIで認識される場所を使用してください。
以下はSceneLabの標準定義のファイル名です。
同じ系列の別ファイルは設定画面から選択できますが、任意のモデルが互換とは限りません。

Anima Aesthetic v1.1
  diffusion: anima-aesthetic-v1.1.safetensors
  text_encoder: qwen_3_06b_base.safetensors
  vae: qwen_image_vae.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: CLIPLoader, CLIPTextEncode, EmptyLatentImage, KSampler, SaveImage, UNETLoader, VAEDecode, VAELoader, LoadImage, VAEEncode, ImageToMask, VAEEncodeForInpaint

Anima Turbo v1.1
  diffusion: anima-turbo-v1.1.safetensors
  text_encoder: qwen_3_06b_base.safetensors
  vae: qwen_image_vae.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: CLIPLoader, CLIPTextEncode, EmptyLatentImage, KSampler, SaveImage, UNETLoader, VAEDecode, VAELoader, LoadImage, VAEEncode, ImageToMask, VAEEncodeForInpaint

Qwen-Image-2.1
  diffusion: qwen_image_2.1_int8_convrot.safetensors
  text_encoder: qwen3vl_8b_int8_convrot.safetensors
  vae: qwen_image_2.1_vae_bf16.safetensors
  アップサンプラー（任意・初期値は「使用しない」）:
    新規生成用: qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors
    編集用: qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: UNETLoader, CLIPLoader, VAELoader, KSampler, VAEDecode, SaveImage, LoadImage, VAEEncode, QwenImage21Cache, TextEncodeQwenImage21, EmptyLatentImage

Qwen-Image-2.1-Turbo
  diffusion: qwen_image_2.1_turbo_int8_convrot.safetensors
  text_encoder: qwen3vl_8b_int8_convrot.safetensors
  vae: qwen_image_2.1_vae_bf16.safetensors
  アップサンプラー（任意・初期値は「使用しない」）:
    新規生成用: qwen3.5_9b_qwen_image_2.1_pe_t2i.int8_convrot.safetensors
    編集用: qwen3.5_9b_qwen_image_2.1_pe_i2i.int8_convrot.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: UNETLoader, CLIPLoader, VAELoader, KSampler, VAEDecode, SaveImage, LoadImage, VAEEncode, QwenImage21Cache, TextEncodeQwenImage21, EmptyLatentImage, ManualSigmas, KSamplerSelect, RandomNoise, SamplerCustomAdvanced, CFGGuider, SaveImageAdvanced

FLUX 3 Image Klein (Distilled INT8)
  diffusion: flux3-image-klein-int8-convrot.safetensors
  text_encoder: qwen3vl_4b_int8_convrot.safetensors
  vae: flux2-vae.safetensors
  アップサンプラー（任意・新規生成／編集共通）:
    qwen3.5_9b_flux3_prompt_upsampler_w4a8.safetensors
  対応: 新規生成・全体編集・範囲編集（矩形指定）
  必要ノード: UNETLoader, CLIPLoader, VAELoader, CLIPTextEncode, KSampler, VAEDecode, SaveImage, LoadImage, EmptyFlux2LatentImage, ReferenceMultiLatent, ConditioningZeroOut, CreateBoundingBoxes, Flux3LayoutPrompt

SDXL (Juggernaut XL Ragnarok)
  checkpoint: juggernautXL_ragnarok.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: CheckpointLoaderSimple, CLIPTextEncode, EmptyLatentImage, KSampler, VAEDecode, SaveImage, LoadImage, VAEEncode, ImageToMask, VAEEncodeForInpaint

Z-Image Turbo
  diffusion: z_image_turbo_bf16.safetensors
  text_encoder: qwen_3_4b.safetensors
  vae: ae.safetensors
  対応: 新規生成・全体編集・範囲編集
  必要ノード: UNETLoader, CLIPLoader, VAELoader, KSampler, VAEDecode, SaveImage, LoadImage, VAEEncode, CLIPTextEncode, ConditioningZeroOut, EmptySD3LatentImage, ModelSamplingAuraFlow, ImageToMask, VAEEncodeForInpaint

Qwen系の範囲編集は、輪郭線を付けた元画像と指示で編集します。
範囲外をピクセル単位で固定する方式ではなく、編集強度スライダーはありません。
Kleinは元画像と指示で編集し、必要に応じて矩形1つで変更位置を指定できます。
範囲外をピクセル単位で固定する方式ではなく、編集強度スライダーはありません。
Z-Image / Anima / SDXL系は全体編集・マスク編集に対応しています。全体編集では編集強度を指定できます。
これらの系列は新規生成用JSONを1ファイル読み込み、編集時に画像・マスク用のノードを追加します。
Qwen-Image 2.1/Turboでは、チャットと編集の「参照画像」から、追加画像を最大4枚選び、人物・衣装・小物などの用途を指定できます。登録済みキャラクターも選択できます。
新規生成で追加画像を指す場合は <image1> から、編集では元画像が <image1>、追加画像は <image2> からです。登録済みキャラクターの画像は追加画像の後に並びます。

アップサンプラーはプロンプト拡張用で、なくても使えます。
使用する場合はtext_encoderと同じ検索先へ配置し、設定画面で選択してください。
使用時にはTextGenerate等のノードも必要です。設定画面の対応確認で確認してください。

LoRA・キーワード：
各モードの「LoRA・キーワード」ボタンから設定します。固定キーワードはLLMへ渡さず、
アップサンプラー処理後に画像モデルへ追加します。
SDXL・Anima・Qwenではネガティブプロンプトも指定できます。LLMには渡さず、
既定のネガティブを残して画像モデルへ追加します。CFG 1では通常効きません。
SDXL・Anima Aesthetic／Turboでは複数のLoRAと強度・トリガーワードを指定できます。
対応するLoRAをComfyUIのlorasフォルダーへ置き、「LoRA一覧を更新」を押します。
「LoRAを追加」でファイルを選び、「追加」を押してください。変更はモデル・モード別に自動保存されます。LoRAは個別にON/OFFを切り替えられます。
独自ワークフローは対象外ですので、ワークフローJSON内に設定して読み込んでください。

ノードについて：
使用するモデルに対応したComfyUIが必要です。
ノードやモデルが見つからない場合は、ComfyUIの更新・導入状況を確認し、再起動後にSceneLabの設定で「ComfyUIに接続・一覧を更新」を押してください。

ユーザー登録ワークフロー:
「設定 → 画像モデル → モデルを新規登録」で「ワークフローを新規登録（API形式JSON）」を選びます。
プロンプトの入力先と画像出力を指定し、必要に応じてSeed・幅・高さの入力先を指定します。登録ワークフローは新規生成用です。
必要なカスタムノードとモデルは、そのワークフローに合わせて別途用意してください。

5. 主な使い方
-------------
・チャット・画像生成：日本語の指示からプロンプトを自動作成して画像を生成できます。また、LLMによるプロンプト作成を省略し、プロンプトを直接入力して生成することも可能です。設定したアップサンプラーや固定キーワードは、直接入力した場合にも適用されます。複数枚の生成では同じ入力プロンプトを使い、Seedを変えながら（自動設定時）生成します。生成した画像は画面下部のギャラリーに保存・表示され、画像を選んで編集したり、プロンプトを確認したりできます。
・画像編集：画像全体、または範囲を指定して編集できます。
・キャラクター：名前・外見メモ・参照画像を登録できます。Qwen-Image 2.1/Turboで、登録したキャラクターを新規生成や編集の参照に使えます。
・探索：テーマに沿って複数のプロンプトから様々な画像を生成します。つけたハート評価やコメントは、次のラウンドの生成に反映されます。
・ひらめき：テーマから発想の材料を用意し、組み合わせ・連想・自由な発想で様々な画像を作ります。
・動画：MiniMax H3のI2V・FL2V・R2V・AddGuideに対応します。シーンごとに素材と指示を設定し、生成候補を比較して採用できます。候補からプロンプトや素材設定を再利用でき、採用した区間をつないでMP4に出力できます。

探索・ひらめきは、JSON不正・件数不一致・必須要素の欠落・重複等の出力不備を、
初回を含む最大10回まで再試行します。画面には「出力を再試行中 2/10」のように現在の試行回数を表示します。
詳しい失敗理由と回数はコンソールウィンドウに出ます。

LLM通信のタイムアウトは1リクエスト300秒です。
LLM待ちの中止はアプリ側の待機を止める方式で、接続先の計算が続く場合があります。
画像生成開始後の中止は、現在の1枚が完了してから反映します。
探索では過去の生成済み候補を全件送るため、ラウンドを重ねると必要コンテキストが増えます。
ひらめきは直近40案のタイトルと材料を参照し、過去プロンプト全文は送りません。

6. 動画モード（MiniMax H3）
-----------------------

「＋ 新しい動画」で動画プロジェクトを作成します。「保存した動画プロジェクト」で切り替え、鉛筆ボタンで名前を変更できます。
シーンは最大50件です。「複製」は直後にシーンを追加し、設定・素材・候補を独立してコピーします。「前へ」「後ろへ」で順番を変更できます。
候補・シーン・プロジェクトを削除すると、それぞれが所有する動画ファイルも削除されます。手元にダウンロードしたMP4は残ります。

生成方式と素材
--------------

・I2V：開始画像を指定します。
・FL2V：開始画像と終了画像を指定します。
・R2V：参照画像（最大9枚）と参照動画（最大3本）を指定します。必要に応じて用途や動きの補足説明を入力できます。
・AddGuide：SceneLabでは「T2V＋AddGuide」を独立した生成方式として選びます。画像ガイド（最大9枚）と動画ガイド（最大3本）を指定し、各ガイドを配置する秒数を設定します。
  AddGuideをI2V・FL2V・R2Vに組み合わせる使い方は、SceneLabでは未対応です。
R2V・AddGuideでは、画像と動画にそれぞれ独立した番号がつきます。配置時刻、素材の使用区間、生成する動画全体の長さは別の設定です。

「素材設定」では左側で素材を選び、右側でプレビューと詳細を確認できます。変更は自動保存され、「閉じる」または画面の外側をクリックして戻れます。
画像はギャラリー、PC内の画像ファイル、または「動画から1コマ選ぶ」から設定できます。動画のコマは静止画として取り込みます。
参照動画・動画ガイドは「プロジェクト内から選択」または「ファイルから取り込む」で追加・差し替えできます。プロジェクト内から選ぶときはカードを選び、「決定」を押します。
動画素材は「使用区間（秒）」で開始・終了を指定し、「全編に戻す」で利用可能な全範囲に戻します。プレビューは保存した区間を再生します。
「補足説明（LLMへの指示・任意）」はH3プロンプトを作成する際に使います。LLMにはテキストのみを送り、生成に使う画像・動画はComfyUIへ直接渡します。

公式H3 Skillの導入
-----------------

初回セットアップの Setup.bat で、Pythonの依存パッケージを導入したあとに公式H3 Skillの取得を案内します。
表示される取得元とライセンスを確認して y を入力すると、MiniMax公式からSkillとガイド2本を取得し、SHA-256を照合して data/h3-prompt-writing/ に保存します。モデル本体とTurbo LoRAはComfyUI側で別途導入します。
手動で配置する場合は、下記のファイルをそれぞれのパスに保存してください。

・data/h3-prompt-writing/SKILL.md
  https://raw.githubusercontent.com/MiniMax-AI/MiniMax-H3/199b7d0e1fd95e7b3eafa8c15eca692534142427/skills/h3-prompt-writing/SKILL.md
・data/h3-prompt-writing/references/base-en.txt
  https://huggingface.co/MiniMaxAI/MiniMax-H3/resolve/1cc7549f2cf0af8ff2f09b24f3c57303c8aa6317/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md
・data/h3-prompt-writing/references/ref-en.txt
  https://huggingface.co/MiniMaxAI/MiniMax-H3/resolve/1cc7549f2cf0af8ff2f09b24f3c57303c8aa6317/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md

導入後、再起動せずにH3プロンプトを作成できます。手入力のH3プロンプトで動画を生成する場合は、この取得手順を省略できます。

候補とプロンプト
----------------

動作指示を入力し、必要に応じて右側の「ショット数（任意）」に1〜30を指定してから、「H3プロンプトを作成」を押します。空欄ならショット数はLLMに任せます。「H3プロンプト確認・編集」では内容を編集・コピーでき、編集は自動保存されます。
「新規候補生成」は現在のH3プロンプトと設定を使います。既存候補は残り、初回の生成結果は採用済み候補がない場合に自動で採用されます。
候補カードを選ぶとメインプレビューが切り替わります。採用動画を切り替える場合は「この候補を採用」を押します。メインプレビュー右側の「採用区間（秒）」は、各シーンをつなぐ「連続再生」と「MP4出力」に反映されます。「動画を保存」では選択中の候補を全編ダウンロードします。
「プロンプト確認」で、記録がある候補の動作指示と実際に使ったH3プロンプトを確認・コピーできます。「プロンプトを再利用」は動作指示・H3プロンプト・記録済みのショット数を戻します。「素材設定も含めて再利用」は生成時の素材とその設定も戻します。
「コマ一覧・プロンプト」で動画のコマと生成情報を確認できます。「動画を保存」で個別のMP4をダウンロードできます。

連続再生とMP4出力
-----------------

「連続再生」と「MP4出力」は、各シーンの採用区間をシーン順につなぎます。未採用のシーンはスキップします。
MP4出力は先頭の採用動画のサイズに合わせ、縦横比の違いは余白で調整します。出力形式は24fps・H.264映像・AACステレオ音声です。
処理完了までSceneLabを起動しておいてください。出力済みMP4はブラウザーから保存でき、SceneLab内には書き出し履歴や出力済みファイルの控えを残しません。

ComfyUIと動画モデル
-------------------

「設定」→「動画モデル」→「MiniMax H3」でモデル本体・共通エンコーダー・VAE・各Turbo LoRAの設定と動作に必要なファイル・ノードを確認できます。ファイル候補は接続先のComfyUIから取得します。
I2V・FL2V・AddGuideはFL2VA本体とFL2V用Turbo LoRAを、R2VはRef2VA本体とRef2V用Turbo LoRAを使います。
Turbo LoRAは各系列に4 Steps版と8 Steps版があります。「Turbo不使用」も選択できます。LoRAを切り替えるとサンプラー・スケジューラーが自動設定に戻り、その後は右欄の「生成パラメータ」で変更できます。
既定のファイルは次のとおりです。モデル重みは同梱していません。

models/diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors
models/text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors
models/vae/minimax_h3_video_vae_int8_convrot.safetensors
models/vae/minimax_h3_audio_vae_fp32.safetensors
models/diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors
models/loras/minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16.safetensors
models/loras/minimax_h3_fl2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors
models/loras/minimax_h3_ref2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors
models/loras/minimax_h3_ref2v_turbo_8step_v1.1_768p_comfyui_bf16.safetensors

動画処理には、セットアップ手順で導入するPyAVとNumPyを使います。
動画処理に使うPythonを指定する場合は、環境変数 SCENELAB_VIDEO_PYTHON に python.exe のフルパスを設定してSceneLabを起動してください。
動画は音声付きMP4として生成します。24fpsでモデルの17k+5フレーム単位へ切り上げるため、設定した秒数より少し長くなることがあります。

7. VRAMの使い分け（任意設定）
----------------------------
設定画面で、LLMと画像生成のVRAMの使い分けを設定できます。
まず「画像生成前のLLMのVRAM解放」は「しない」で試せます。
同じGPUでLLMと画像生成を使う場合、必要に応じてOllama / LM Studio /
Strata（完全アンロード）/ Strata（VRAM Elastic）を選びます。
この操作は127.0.0.1・localhostなど、このPC上のLLM接続先に限ります。

Ollama: keep_alive: 0による解放を使用します。
LM Studio: Just in Time Model Loadingをオンにすると、次のLLM要求時に再ロードできます。
Strata（完全アンロード）: 対応APIと自動ロードを確認してから解放します。
  VRAMを大きく空けられる一方、次の要求でモデル全体のロード時間がかかります。

Strata（VRAM Elastic）:
・対応するStrataの起動設定JSONに "vram_elastic": true を追加し、Strataを再起動してください。
・指定値はGPU全体の目標空き容量です（初期値16000 MiB）。モデルの一部はVRAMに残ります。
・画像生成前にキャッシュを調整し、次のLLM要求前に復元を試みます。
  目標量まで空かない・全量を復元できない場合も処理を続けます。

「画像生成後にComfyUIのモデルをアンロード」は別の設定で、初期状態はオフです。
オンの場合は連続生成終了後に画像モデルを解放し、次のLLMが使えるVRAMを増やします。
次回の画像生成では画像モデルの再ロード時間がかかる場合があります。

8. 保存・更新・バックアップ
------------------
設定と作品はSceneLab/dataフォルダー内に保存されます。
以下のパスはdataフォルダーからの相対パスです。
・llm_connection.local.json: LLM接続・暗号化したAPIキー
・comfy_connection.local.json: ComfyUI接続
・model_settings.local.json: モデル・モード別のパラメータ
・custom_models.local.json: 追加モデル・登録ワークフロー
・gallery/: 画像と付随データ
・characters/: キャラクターと参照画像
・exploration_data/ / inspiration_data/: テーマ・候補・評価等
・video_projects/: 動画プロジェクト、シーン設定、参照素材、候補・採用区間の情報
・videos/: 候補動画と生成時の記録
・video_models.json: MiniMax H3のモデル・Turbo LoRAのファイル設定
・h3-prompt-writing/: 取得済みのMiniMax公式H3 Skillとガイド

SceneLabを終了してから、更新時はこれまでの data/ を新しい版のフォルダーへ、バックアップ時は別の場所へ、丸ごとコピーしてください。動画プロジェクト、候補動画、H3 Skillとガイドも一緒に引き継げます。
ブラウザーから保存したMP4とComfyUI側のモデル重みは data/ の外にあるため、必要に応じてそれぞれの保存先でバックアップしてください。
別PC・別WindowsユーザーではAPIキーを再入力してください。
data/がない場合は起動時に空のフォルダーを作成します。

9. 困ったとき
-------------
・Pythonが見つからない: ターミナルでpython --versionを確認してください。
・LLMに接続できない: API URL・ポート・モデルID・APIキー・サーバーの起動状態を確認。
・ノードやモデルが見つからない: ComfyUI側の導入と配置を確認し、再起動して一覧を更新。
・JSONのエラー: LLMの出力が要求形式に合っていない場合があります。
  自動再試行のログを確認し、少ない案数や別のLLMでも試してください。
・クラウドの429/503: 表示された残高・利用上限・混雑等の理由を確認してください。
・更新後に画面の動作がおかしい: 古いSceneLabを終了して起動し直し、画面を再読み込み。
・コンソールウィンドウの[timing]: LLM・画像生成・VRAM調整等の処理時間です。
  [strata VRAM]のafterは調整後の報告値、beforeは前回の参考値で古い場合があります。

参考（外部サービスの仕様は変更される場合があります）
----------------------------------------------------
ComfyUI公式: https://github.com/Comfy-Org/ComfyUI
Qwenノード実装: https://github.com/Comfy-Org/ComfyUI/blob/master/comfy_extras/nodes_qwen.py
Strata公式: https://github.com/Niko1221/Strata
Strata VRAM Elastic: https://github.com/Niko1221/Strata/blob/main/docs/VRAM_ELASTIC.md
Anima（モデル定義の参照元）: https://huggingface.co/circlestone-labs/Anima

10. 公開範囲とライセンス
----------------------
SceneLabはWindows向け・同じPCのブラウザーから操作するローカルアプリです。
複数ユーザー運用やインターネット向けサーバー運用、他OSの動作保証は対象外です。

SceneLab本体: MIT（SceneLab直下のLICENSE）。Copyright (c) 2026 sora242。
公式ワークフロー由来の部分: Comfy OrgのMIT表示と、ComfyUI_examplesの許諾・免責条項を同梱しています。
再配布時はSceneLab直下のLICENSE、app/THIRD_PARTY_NOTICES.md、app/LICENSES/を含めてください。
モデル・外部ソフトは非同梱で、SceneLabのMITとは別条件です。
特にQwen-Image 2.1/Turbo・Anima・FLUX 3 Kleinは独自の利用条件があります。
SDXL派生モデルも、実際に取得するチェックポイントの配布元の条件に従ってください。
モデルと生成画像の条件を混同せず、配布元の最新ライセンスを確認してください。
外部由来部分の出所とライセンスの詳細はTHIRD_PARTY_NOTICES.mdを参照してください。
