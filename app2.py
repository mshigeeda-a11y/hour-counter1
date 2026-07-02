import streamlit as st
import pandas as pd
import datetime
import os
import re

st.set_page_config(page_title="出欠総合確認・集計システム", layout="wide")

st.markdown("# 🏫 出欠確認・クラス一括合体システム (Web版)")
st.write("ファイルを月ごと・クラスごとに複数ドロップすると、自動でクラス別に合体してルールチェックや集計を行います。")

# ─── 1. ファイル名から学年クラスの情報を抜き出す関数 ───
def parse_filename_info(filename):
    """
    ファイル名（例: 2026_1_2_D_入力状況.csv -> 高2D）から学年・クラス・中高を判定する
    規則：
    第2要素: 0=中学, 1=高校
    第3要素: 学年 (1〜3)
    第4要素: クラス (A〜Z)
    """
    # 拡張子を除いたベース名を取得
    base_name = os.path.splitext(filename)[0]
    parts = base_name.split('_')
    
    if len(parts) >= 4:
        try:
            school_type_code = parts[1] # '0' or '1'
            grade = parts[2]            # '1', '2', '3'
            cls = parts[3]              # 'A', 'B', 'C' ...
            
            school_type = "中" if school_type_code == "0" else "高"
            class_name = f"{school_type}{grade}{cls}" # 例: 高2D, 中1A
            return {
                "中高": "中学校" if school_type_code == "0" else "高校",
                "学年": f"{school_type}{grade}", # 中1, 高2
                "クラス名": class_name
            }
        except Exception:
            return {"中高": "不明", "学年": "不明", "クラス名": "不明"}
    return {"中高": "不明", "学年": "不明", "クラス名": "不明"}


# ─── 2. ロジック部分（従来の出欠チェック） ───
def extract_perfect_lessons_report(df):
    periods = df.iloc[1].tolist()
    current_date = None
    date_to_indices = {}
    for idx, col in enumerate(df.columns):
        if idx < 2: continue
        if not col.startswith('Unnamed:'):
            current_date = col
        if current_date not in date_to_indices:
            date_to_indices[current_date] = []
        date_to_indices[current_date].append((idx, periods[idx]))
        
    report_records = []
    
    def clean_period(p):
        if pd.isna(p): return ""
        p_str = str(p).strip()
        if p_str.endswith('.0'): p_str = p_str[:-2]
        return p_str

    for d_str, indices in date_to_indices.items():
        try:
            month, day = map(int, d_str.split('/'))
            date_obj = datetime.date(2026, month, day)
            weekday = date_obj.weekday()
        except Exception:
            continue
            
        if weekday in [5, 6]: continue
            
        max_period = 7 if weekday in [2, 3] else 6
        weekday_name = ["月", "火", "水", "木", "金", "土", "日"][weekday]
        
        hr_idx = None
        for idx, p in indices:
            if clean_period(p) == 'HR':
                hr_idx = idx
                break
        
        valid_lesson_cols = []
        empty_lesson_count = 0
        has_any_lesson_input = False
        
        for idx, p in indices:
            p_clean = clean_period(p)
            if p_clean in ['HR', 'SHR', '思索', '']: continue
            try:
                if int(p_clean) > max_period: continue
            except ValueError: continue
            
            valid_lesson_cols.append(idx)
            if df.iloc[2:, idx].isna().all():
                empty_lesson_count += 1
            else:
                has_any_lesson_input = True
                
        if len(valid_lesson_cols) > 0 and empty_lesson_count == len(valid_lesson_cols):
            continue
            
        is_hr_missing = False
        if has_any_lesson_input:
            if hr_idx is None or df.iloc[2:, hr_idx].isna().all():
                report_records.append({
                    "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                    "対象 (時限/生徒名)": "HR (全員)",
                    "判定結果": "📅 HRが未入力です"
                })
                is_hr_missing = True

        if not is_hr_missing:
            for s_idx, row in df.iloc[2:].iterrows():
                name = row.iloc[1]
                if pd.isna(name): continue
                
                day_vals = {clean_period(p): row.iloc[i] for i, p in indices}
                hr_val = str(day_vals.get('HR', '')).strip()
                
                if '欠席' in hr_val:
                    for idx, p in indices:
                        p_clean = clean_period(p)
                        if p_clean in ['HR', 'SHR', '思索', '']: continue
                        try:
                            if int(p_clean) > max_period: continue
                        except ValueError: continue
                            
                        val = df.iloc[s_idx, idx]
                        if isinstance(val, str) and '出席' in val:
                            report_records.append({
                                "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                                "対象 (時限/生徒名)": f"{p_clean}時間目 ({name})",
                                "判定結果": "❌ HR欠席日なのに「出席」が入っています"
                            })

                elif '早退' in hr_val:
                    for idx, p in indices:
                        p_clean = clean_period(p)
                        if p_clean in ['5', '6', '7']:
                            try:
                                if int(p_clean) > max_period: continue
                            except ValueError: continue
                            val = df.iloc[s_idx, idx]
                            if isinstance(val, str) and '出席' in val:
                                report_records.append({
                                    "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                                    "対象 (時限/生徒名)": f"{p_clean}時間目 ({name})",
                                    "判定結果": "⚠️ HR早退なのに後半の授業が「出席」のままです"
                                })

        for idx, p in indices:
            p_clean = clean_period(p)
            if p_clean in ['HR', 'SHR', '思索', '']: continue
            try:
                if int(p_clean) > max_period: continue
            except ValueError: continue
                
            column_values = df.iloc[2:, idx]
            
            if column_values.isna().all():
                report_records.append({
                    "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                    "対象 (時限/生徒名)": f"{p_clean}時間目 (全員)",
                    "判定結果": "📅 完全未入力"
                })
            else:
                has_selective_missing = False
                for s_idx, row in df.iloc[2:].iterrows():
                    name = row.iloc[1]
                    if pd.isna(name): continue
                    
                    cell_val = df.iloc[s_idx, idx]
                    if pd.isna(cell_val) or str(cell_val).strip() == "":
                        day_vals = {clean_period(per): df.iloc[s_idx, i] for i, per in indices}
                        hr_val = str(day_vals.get('HR', '')).strip()
                        if is_hr_missing or ('欠席' not in hr_val and '公欠' not in hr_val):
                            has_selective_missing = True
                            break
                
                if has_selective_missing:
                    report_records.append({
                        "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                        "対象 (時限/生徒名)": f"{p_clean}時間目 (全員)",
                        "判定結果": "⚠️ 選択科目などの入力漏れ（空白）があります"
                    })
                
                has_pipe = column_values.dropna().astype(str).str.contains(r'｜|\||│').any()
                if has_pipe:
                    report_records.append({
                        "日付": f"{datetime.date(2026, month, day).strftime('%m/%d')}({weekday_name})",
                        "対象 (時限/生徒名)": f"{p_clean}時間目 (全員)",
                        "判定結果": "✏️ 授業が重複して入っています"
                    })
                    
    return pd.DataFrame(report_records)


# ─── 3. 画面描画とファイル処理 ───
uploaded_files = st.file_uploader(
    "【出欠CSVファイル】を何個でもまとめてドラッグ＆ドロップしてください", 
    type="csv", 
    accept_multiple_files=True
)

if uploaded_files:
    # クラスごとに月ファイルをまとめるための辞書を用意
    # 例： class_file_map["高2D"] = [4月のdf, 5月のdf...]
    class_file_map = {}
    
    for f in uploaded_files:
        info = parse_filename_info(f.name)
        c_name = info["クラス名"]
        
        # CSV読み込み
        try:
            df = pd.read_csv(f, encoding='utf-8')
        except Exception:
            f.seek(0)
            df = pd.read_csv(f, encoding='cp932')
            
        if c_name not in class_file_map:
            class_file_map[c_name] = []
        class_file_map[c_name].append(df)
        
    st.success(f"計 {len(uploaded_files)} 個のファイルを読み込み、{len(class_file_map)} 個のクラスに自動分類しました。")
    
    # 全クラスの総合結果を溜めるリスト
    all_class_reports = []

    # クラスごとに月ファイルを「横に合体（マージ）」して解析する
    for c_name, df_list in class_file_map.items():
        # 同一クラスの複数月ファイルを日付順（列方向）にドッキング
        # 1列目(学籍番号)と2列目(氏名)は共通なので、3列目以降を結合する
        base_df = df_list[0].copy()
        
        for extra_df in df_list[1:]:
            # 3列目以降の出欠データを右側につなげる
            extra_cols = extra_df.iloc[:, 2:]
            base_df = pd.concat([base_df, extra_cols], axis=1)
            
        # 合体した巨大なクラスデータに対してルールチェックを実行！
        report_df = extract_perfect_lessons_report(base_df)
        
        if not report_df.empty:
            report_df["クラス"] = c_name
            all_class_reports.append(report_df)

    # ─── 📊 タブで画面表示を切り替える ───
    tab1, tab2 = st.tabs(["📊 1. 学年・クラス別 集計状況", "📋 2. クラス別 合体詳細エラー一覧"])
    
    if all_class_reports:
        # すべてのエラーデータを1つに合体
        total_report_df = pd.concat(all_class_reports, ignore_index=True)
        # 列の順番を綺麗にする
        total_report_df = total_report_df[["クラス", "日付", "対象 (時限/生徒名)", "判定結果"]]
        
        with tab1:
            st.subheader("💡 エラーや入力漏れの発生回数（集計）")
            
            # クラスごとのエラー件数を集計
            summary_df = total_report_df.groupby(["クラス", "判定結果"]).size().reset_index(name="発生件数")
            
            # グラフや見やすい表で出す
            col1, col2 = st.columns([1, 2])
            with col1:
                st.write("**【クラス別の累計エラー数】**")
                class_counts = total_report_df["クラス"].value_counts().reset_index()
                class_counts.columns = ["クラス", "総エラー件数"]
                st.dataframe(class_counts, use_container_width=True)
            
            with col2:
                st.write("**【内訳データ】**")
                st.dataframe(summary_df, use_container_width=True)
                
            # メトリック（要約カード）の表示
            st.write("**【項目別の警告総数】**")
            cols = st.columns(4)
            issues = total_report_df["判定結果"].value_counts()
            for i, (issue_name, count) in enumerate(issues.items()):
                with cols[i % 4]:
                    st.metric(label=issue_name, value=f"{count} 件")

        with tab2:
            st.subheader("🔍 クラスごとの詳細タイムライン")
            st.write("月をまたいで日付順に結合されたエラーの詳細です。右上のボタンでExcel等へのコピーも可能です。")
            
            # クラスごとにフィルターできるようにする
            selected_class = st.selectbox("表示するクラスを絞り込む", ["すべてのクラス"] + sorted(list(class_file_map.keys())))
            
            if selected_class == "すべてのクラス":
                st.dataframe(total_report_df, use_container_width=True, height=500)
            else:
                filtered_df = total_report_df[total_report_df["クラス"] == selected_class]
                st.dataframe(filtered_df, use_container_width=True, height=500)
    else:
        with tab1:
            st.success("✨ 素晴らしい！すべてのクラス、すべての月で入力漏れや重複ルール違反はありません！")
        with tab2:
            st.success("✨ チェック対象のデータがありません。")