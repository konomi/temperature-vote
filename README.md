# 教室の温度感アプリ

教室にいる学生がスマートフォンやPCから「とても寒い・寒い・適温・暑い・とても暑い」の5段階と4×4の着席位置を回答し、直近90分の5分ごとの平均と標準偏差、座席別の直近30分の平均を確認できるStreamlitアプリです。

## 起動方法

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

教室内の端末から使う場合は、アプリを起動するPCと端末が同じネットワークに接続されていることを確認し、起動PCのIPアドレスとStreamlitのポート（通常8501）でアクセスしてください。必要なら `streamlit run app.py --server.address 0.0.0.0` でLANからの接続を有効にします。

回答はアプリと同じフォルダの `classroom_temperature.db` にSQLite形式で保存されます。入力値は匿名の温度感（とても寒い=-2、寒い=-1、適温=0、暑い=1、とても暑い=2）と着席位置（前方左から4×4）です。以前の回答は引き継がれますが、着席位置が記録されていない回答は座席別ヒートマップに含まれません。グラフはページ再読み込み時に最新データへ更新されます。
