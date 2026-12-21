"""design.apply 가 만든 마지막 HTML 위에 덧씌움. 숫자·판정 글자는 이미 있는 HTML 조각을 그대로 옮겨 쓴다(세 보기 한 글자도 같게).
새로 들어가는 것은 <!--x--> ... <!--/x--> 로 감쌈(숫자 대조 스크립트가 따로 봄): 부품별 순위 값, 쪽 번호, 검수형 날짜, 기준·비유 줄.
JS 꺼짐: 모든 구역이 요약 → 엔지니어 → 검수형 순서로 보임. JS 켜짐: ?view=summary|engineer|audit (기본 summary)."""
import re, html, json
import numpy as np
from .report import where_html, KIND_KEY, _i18n, flag_order

V = ('summary', 'engineer', 'audit')
TXT = {
    'ko': dict(tabs=('요약', '엔지니어', '검수(보수형)'), tabs_l='보기 바꾸기',
               purpose={'general': '시각화·디지털트윈용 경량화 기준으로 판정', 'visual': '시각화(보이는 모양·색) 기준으로 판정',
                        'simulation': '로봇·물리 시뮬레이션용 형상 기준으로 판정(시각화·디지털트윈 포함)'},
               scope_out='구조·유동 해석 정확도는 측정 범위 밖',
               crit_tol='기준 ≤ {t} mm', crit_none='고객 공차 미지정', crit_ref='참고 기준 ≤ 부품 크기의 {p}% (OmniMetric 기본 기준)',
               paper='종이 한 장 두께(약 0.1 mm)보다 얇은 차이',
               meas='측정함', nomeas='측정 안 함',
               m=dict(shape='형상 차이', size='크기·위치', holes='구멍', parts='부품 수', names='부품 이름', hierarchy='계층', attributes='속성',
                      uv='UV', materials='재질 지정', instances='인스턴스', visual='보이는 모양', color='색·텍스처', mass='부피', physics='물리 값'),
               nm_always=('구조·유동 해석', '재질 물성(밀도·강도)'), nm_color='색·텍스처(원본에 없음)',
               sample='샘플 리포트 ({s})', rel='부품 크기 대비 {:.3f}%', setting='감축 설정 {p}% →',
               eng='엔지니어 보기', eng_s='차이 지도 · 부품별 순위 · 지표 표 · 고칠 곳', mytol='내 공차로 보기', mytol_u='mm', mytol_res='{n}개 중 {ok}개 안 · {bad}개 넘음 — 아래 표에 ○ / ✕ 표시 (엔터: 표로 이동)', mytol_none='이 리포트에는 공차로 볼 부품 값이 없습니다',
               mytol_all=dict(ok_c='모델 전체 안 — 계산 상한 {ub} mm까지', ok='모델 전체 안 — 최대 {mx} mm', border='경계 — 실측 최대 {mx} mm는 안, 계산 상한 {ub} mm는 넘음', bad='모델 전체 넘음 — 최대 {mx} mm', surf='표면 {w} 안'), mytol_note='참고용 표시입니다. 리포트 판정은 바뀌지 않습니다(판정은 표의 판정 칸).', csv='부품별 값 CSV',
               cond='측정 조건 요약', uq='고유 형상',
               parts='부품별 최대 차이 순위', parts_s='원본 표면 표본 점 → 결과까지 거리, 부품(연결된 덩어리)별 최대 · 표본 점 기준 참고 값(측정 최대는 표 G1)',
               ph=('순위', '부품', '최대 차이', '표본 점', '상태'), only='불합격·주의만 보기', sort='차이 큰 순', g1here='G1 최대 지점 포함',
               st=dict(fail='불합격', warn='주의', ref='참고'), miss='결과에 없음', noparts='부품별 값 없음(단위 정보 없음 또는 표본 없음)',
               fix='고칠 곳', nofix='고칠 곳 없음 — 치명·주의 항목이 없습니다.', fixh=('부품·항목', '이유', '고치는 방법(제안)'),
               aud='검수형 리포트', a_no='리포트 번호', a_date='날짜', a_eng='엔진', a_preset='용도 기준', a_draft='자체 점검 — 발행된 리포트 아님',
               a_tbl='1. 지표 표', a_over='2. 종합 판정', a_score='참고: 종합 점수 {s} / 100 (판정은 위 표와 판정 규칙으로 정함)',
               a_fact='최대 차이 {v}로 측정됨({t})', a_tnone='기준 미지정', a_tset='공차 {t}',
               a_cond='4. 측정 조건', a_rep='5. 재현 정보', a_def='6. 용어 정의', a_rule='3. 판정 규칙', a_sign='7. 확인',
               a_signs=('담당', '검토', '승인'), a_sign_rows=('이름', '날짜', '서명'), a_seal=True, a_seal_rev=False, a_seal_opt=('담당·검토·승인', '작성·검토·승인'),
               a_samples='표본 점', a_method='측정 방법', a_align='정렬', a_noalign='적용 안 함(원래 좌표 그대로)', a_tool='변환 도구·설정', a_tool_none='기록 없음',
               a_sym='판정 기호: ✓ 합격 · △ 검토 · ✕ 불합격 · – 참고(판정에 쓰지 않음)', a_print='인쇄 · PDF', a_note='모든 길이는 mm, 소수 셋째 자리'),
    'en': dict(tabs=('Summary', 'Engineer', 'Audit'), tabs_l='Change view',
               purpose={'general': 'Judged for visualization & digital twin use', 'visual': 'Judged for visualization (visible shape and color)',
                        'simulation': 'Judged on shape criteria for robot / physics simulation use (includes visualization & digital twin)'},
               scope_out='Structural/flow analysis accuracy is outside the measured scope',
               crit_tol='Limit ≤ {t} mm', crit_none='No customer tolerance set', crit_ref='Reference limit ≤ {p}% of part size (OmniMetric default limit)',
               paper='thinner than a sheet of paper (about 0.1 mm)',
               meas='Measured', nomeas='Not measured',
               m=dict(shape='shape difference', size='size and position', holes='holes', parts='part count', names='part names', hierarchy='hierarchy', attributes='attributes',
                      uv='UV', materials='material assignment', instances='instances', visual='visible shape', color='color and texture', mass='volume', physics='physics values'),
               nm_always=('structural/flow analysis', 'material properties (density, strength)'), nm_color='color and texture (none in original)',
               sample='Sample report ({s})', rel='{:.3f}% of part size', setting='Reduction setting {p}% →',
               eng='Engineer view', eng_s='Difference map · per-part ranking · metrics table · what to fix', mytol='Check with my tolerance', mytol_u='mm', mytol_res='{ok} of {n} within · {bad} over — marked ○ / ✕ in the table below (Enter: go to table)', mytol_none='No per-part values to check in this report',
               mytol_all=dict(ok_c='Whole model within — up to the computed upper bound {ub} mm', ok='Whole model within — max {mx} mm', border='Borderline — measured max {mx} mm is within, computed upper bound {ub} mm is over', bad='Whole model over — max {mx} mm', surf='{w} of the surface within'), mytol_note='Reference marks only. The report verdict does not change (see the verdict column).', csv='Per-part values (CSV)',
               cond='Measurement summary', uq='Unique geometry',
               parts='Per-part max difference ranking', parts_s='Distance from original surface sample points to the result, max per part (connected piece) · sample-based reference (measured max is G1)',
               ph=('Rank', 'Part', 'Max difference', 'Sample points', 'Status'), only='Fail / review only', sort='Largest first', g1here='contains the G1 max point',
               st=dict(fail='Fail', warn='Review', ref='Ref.'), miss='Missing in result', noparts='No per-part values (no unit or no samples)',
               fix='What to fix', nofix='Nothing to fix — no fail or review items.', fixh=('Part / item', 'Reason', 'How to fix (suggestion)'),
               aud='Audit report', a_no='Report no.', a_date='Date', a_eng='Engine', a_preset='Use case', a_draft='Self-check — not an issued report',
               a_tbl='1. Metrics table', a_over='2. Overall verdict', a_score='Reference: overall score {s} / 100 (the verdict is set by the table and the verdict rules)',
               a_fact='Max difference measured as {v} ({t})', a_tnone='no reference set', a_tset='tolerance {t}',
               a_cond='4. Measurement conditions', a_rep='5. Reproduction', a_def='6. Definitions', a_rule='3. Verdict rules', a_sign='7. Sign-off',
               a_signs=('Prepared', 'Reviewed', 'Approved'), a_sign_rows=('Name', 'Date', 'Signature'), a_seal=False,
               a_samples='Sample points', a_method='Method', a_align='Alignment', a_noalign='Not applied (original coordinates)', a_tool='Conversion tool / setting', a_tool_none='Not recorded',
               a_sym='Verdict symbols: ✓ Pass · △ Review · ✕ Fail · – Ref. (not used for the verdict)', a_print='Print · PDF', a_note='All lengths in mm, three decimals'),
    'ja': dict(tabs=('概要', 'エンジニア', '検査用'), tabs_l='表示の切り替え',
               purpose={'general': '可視化・デジタルツイン用途の基準で判定', 'visual': '可視化（見える形状・色）の基準で判定',
                        'simulation': 'ロボット・物理シミュレーション用途の形状基準で判定（可視化・デジタルツインを含む）'},
               scope_out='構造・流体解析の精度は測定範囲外',
               crit_tol='基準 ≤ {t} mm', crit_none='お客様の許容差 未指定', crit_ref='参考基準 ≤ 部品寸法の {p}%（OmniMetric 標準基準）',
               paper='紙1枚の厚さ（約0.1 mm）より小さい差',
               meas='測定済み', nomeas='測定対象外',
               m=dict(shape='形状差', size='サイズ・位置', holes='穴', parts='部品数', names='部品名', hierarchy='階層', attributes='属性',
                      uv='UV', materials='マテリアル割り当て', instances='インスタンス', visual='見える形状', color='色・テクスチャ', mass='体積', physics='物理値'),
               nm_always=('構造・流体解析', '材料物性（密度・強度）'), nm_color='色・テクスチャ（元モデルになし）',
               sample='サンプルレポート（{s}）', rel='部品寸法比 {:.3f}%', setting='削減設定 {p}% →',
               eng='エンジニア表示', eng_s='差分マップ・部品別ランキング・指標表・修正箇所', mytol='自分の許容差で見る', mytol_u='mm', mytol_res='{n}件中 {ok}件 範囲内 · {bad}件 超過 — 下の表に ○ / ✕ 表示（Enter: 表へ移動）', mytol_none='このレポートには許容差で見る部品の値がありません',
               mytol_all=dict(ok_c='モデル全体 範囲内 — 計算上限 {ub} mm まで', ok='モデル全体 範囲内 — 最大 {mx} mm', border='境界 — 実測最大 {mx} mm は範囲内、計算上限 {ub} mm は超過', bad='モデル全体 超過 — 最大 {mx} mm', surf='表面の {w} が範囲内'), mytol_note='参考表示です。レポートの判定は変わりません（判定は表の判定欄）。', csv='部品別の値（CSV）',
               cond='測定条件の要約', uq='固有形状',
               parts='部品別 最大差ランキング', parts_s='元モデル表面のサンプル点から結果までの距離、部品（連結した塊）ごとの最大・サンプル点に基づく参考値（実測最大は表の G1）',
               ph=('順位', '部品', '最大差', 'サンプル点', '状態'), only='不合格・要確認のみ', sort='差の大きい順', g1here='G1 最大点を含む',
               st=dict(fail='不合格', warn='要確認', ref='参考'), miss='結果になし', noparts='部品別の値なし（単位情報またはサンプルなし）',
               fix='修正箇所', nofix='修正箇所なし — 不合格・要確認の項目はありません。', fixh=('部品・項目', '理由', '修正方法（提案）'),
               aud='検査用レポート', a_no='レポート番号', a_date='日付', a_eng='エンジン', a_preset='用途基準', a_draft='セルフチェック — 正式発行のレポートではありません',
               a_tbl='1. 指標表', a_over='2. 総合判定', a_score='参考：総合スコア {s} / 100（判定は上の表と判定規則で決まります）',
               a_fact='最大差 {v} と測定（{t}）', a_tnone='基準未設定', a_tset='許容差 {t}',
               a_cond='4. 測定条件', a_rep='5. 再現情報', a_def='6. 用語の定義', a_rule='3. 判定規則', a_sign='7. 確認',
               a_signs=('作成', '確認', '承認'), a_sign_rows=('氏名', '日付', '印'), a_seal=True,
               a_samples='サンプル点', a_method='測定方法', a_align='位置合わせ', a_noalign='適用なし（元の座標のまま）', a_tool='変換ツール・設定', a_tool_none='記録なし',
               a_sym='判定記号：✓ 合格・△ 要確認・✕ 不合格・– 参考（判定に使わない）', a_print='印刷・PDF', a_note='長さはすべて mm、小数第3位まで'),
}

FIX = {'ko': dict(MISSING='결과 파일에 이 부품이 빠졌습니다 — 내보내기 설정(숨김·필터·선택 범위)을 확인하고 다시 변환', COLLAPSE='이 부품은 감축에서 빼거나 감축률을 낮춰 다시 변환',
                  LOW_TEXTURE_VISUAL='색·재질 내보내기(정점 색·텍스처) 설정을 확인', INFO_LOSS='부품 이름·속성을 유지하는 내보내기 설정을 확인',
                  LOW_HAUSDORFF='차이가 큰 부품의 감축률을 낮춰 다시 변환', HOLE_CLOSED='구멍이 있는 부품의 감축률을 낮춰 다시 변환', HOLE_NEW='새로 생긴 구멍 부근의 감축률을 낮춰 다시 변환',
                  SCALE='내보내기 단위(mm·m) 설정을 확인', OFFSET='원점·좌표계 설정을 확인', PART_SPLIT='부품을 메시 하나로 묶어 저장하는 내보내기 설정을 확인(조각마다 따로 쓰지 않게)', PART_MERGE='부품마다 따로 저장하는 내보내기 설정을 확인(한 메시로 합치지 않게)', _='해당 항목을 확인한 뒤 다시 변환'),
       'en': dict(MISSING='This part is missing in the result — check export settings (hidden, filter, selection) and convert again', COLLAPSE='Exclude this part from reduction or lower its reduction ratio and convert again',
                  LOW_TEXTURE_VISUAL='Check color / material export (vertex color, texture)', INFO_LOSS='Check export settings that keep part names and attributes',
                  LOW_HAUSDORFF='Lower the reduction ratio of the part with the largest difference', HOLE_CLOSED='Lower the reduction ratio of parts with holes', HOLE_NEW='Lower the reduction ratio near the new hole',
                  SCALE='Check the export unit (mm / m)', OFFSET='Check the origin / coordinate system', PART_SPLIT='Check export settings that keep each part as one mesh (not one mesh per piece)', PART_MERGE='Check export settings that keep parts separate (not merged into one mesh)', _='Check this item and convert again'),
       'ja': dict(MISSING='結果ファイルにこの部品がありません — エクスポート設定（非表示・フィルター・選択範囲）を確認して再変換', COLLAPSE='この部品を削減対象から外すか、削減率を下げて再変換',
                  LOW_TEXTURE_VISUAL='色・マテリアルのエクスポート（頂点カラー・テクスチャ）設定を確認', INFO_LOSS='部品名・属性を保持するエクスポート設定を確認',
                  LOW_HAUSDORFF='差の大きい部品の削減率を下げて再変換', HOLE_CLOSED='穴のある部品の削減率を下げて再変換', HOLE_NEW='新しい穴の付近の削減率を下げて再変換',
                  SCALE='エクスポート単位（mm・m）を確認', OFFSET='原点・座標系の設定を確認', PART_SPLIT='部品を1つのメッシュにまとめて保存するエクスポート設定を確認（断片ごとに分けない）', PART_MERGE='部品ごとに分けて保存するエクスポート設定を確認（1つのメッシュに結合しない）', _='該当項目を確認して再変換')}

HOW = {'ko': dict(G1='원본·결과 표면의 표본 점에서 양방향으로 잰 거리 중 최대(표본 밖도 삼각형을 나눠 더 잼 · 계산 상한은 부록, 판정에 안 씀)', G2='표본 점 양방향 거리의 단순 평균',
                  G3='원본과 결과의 전체 대각선 길이 비', G4='원본과 결과의 중심 사이 거리(정렬했으면 정렬 이동 거리)', G7='원본 파일 부품 기준 부품 수(조각 메시는 부모 부품 하나로) — 원본·결과 파일마다 부품 나누는 방식이 다를 수 있음', I1='부품 이름·계층·속성·재질·인스턴스 유지 비율',
                  M1='닫힌 부피의 변화율', V1='14방향(보는 각도) 그림을 원본과 겹쳐 본 점수 = 6. 용어의 형상 시각 점수', C1='보이는 표면의 색 차이(ΔE)', X1='같은 엔진의 다른 계산 방법으로 최대 거리를 다시 잼'),
       'en': dict(G1='Max of two-way distances at surface sample points (more points measured by splitting triangles · the computed upper bound is in the appendix, not used for the verdict)', G2='Plain mean of two-way sample distances',
                  G3='Ratio of overall diagonal, result vs original', G4='Distance between centers (alignment shift if aligned)', G7='Part count by source part (fragment meshes count as their parent) — files may split parts differently', I1='Share of names, hierarchy, attributes, materials, instances kept',
                  M1='Change of closed volume', V1='Score from overlaying 14 views (viewing angles) with the original = the shape visual score in 6. Definitions', C1='Color difference (ΔE) of visible surface', X1='Max distance re-measured by a separate method in the same engine'),
       'ja': dict(G1='表面サンプル点で双方向に測った距離の最大（サンプル外も三角形を分割して追加測定・計算上限は付録、判定に使わない）', G2='サンプル点の双方向距離の単純平均',
                  G3='全体対角線の長さの比（結果／元モデル）', G4='中心間の距離（位置合わせ時はその移動量）', G7='元ファイルの部品単位の部品数（断片メッシュは親部品1つ）— ファイルごとに部品の分け方が異なる場合あり', I1='部品名・階層・属性・マテリアル・インスタンスの保持率',
                  M1='閉じた体積の変化率', V1='14方向（見る角度）の画像を元モデルと重ねたスコア = 6. 用語の外観形状スコア', C1='見える表面の色差（ΔE）', X1='同じエンジンの別の計算方法で最大距離を再測定')}

T7 = {'ko': dict(limit='이 리포트에서 재지 않음: {l} — 필요하면 따로 확인', nm_flow='구조·유동 해석 정확도', nm_mass='질량·관성',
                 basis=('모양', '이름', '계층'), uses={'general': '시각화·디지털트윈', 'visual': '시각화', 'simulation': '시각화·디지털트윈·로봇 시뮬레이션'},
                 concl={'pass': '{b} 기준 합격 → {u}에 쓸 수 있는 형상', 'warn': '{b} 기준 검토 필요 → 판정 이유를 확인한 뒤 사용', 'fail': '{b} 기준 불합격 → 고칠 곳을 확인한 뒤 다시 변환', 'ref': '{b} 기준 참고 결과'},
                 frac='약 1/{n}', pct='약 {p}%', times='{x}배', tiny='1/100 미만',
                 crit_t='기준 ≤ {t} mm의 {f}', crit_r='참고 기준 약 {m} mm의 {f}',
                 crit_rs='고객 공차 미지정 · 참고 기준 = 최대 차이가 난 부품(크기 {L} mm)의 {p}% (OmniMetric 기본 기준) · 부품마다 기준이 다름: {w}', w_in='모든 부품이 기준 안', w_out='기준을 넘는 부품 있음', crit_rs0='고객 공차 미지정',
                 tolref='참고 ≤ 약 {m} mm', g1conf='확정 최대 · X1 독립 재측정과 같음', g1diff='확정 최대 · X1 독립 재측정 {x}와 다름(확인 필요)', g1only='확정 최대',
                 g1why='G1·G2는 고객 공차가 없어 참고(판정에 안 씀) — 판정은 {rng} 항목으로. 고객 공차를 주면 G1로 판정',
                 g6why='보이는 구멍 수(작은 구멍 포함)는 참고 — 판정은 원본 구멍이 메워졌는지·새 구멍이 생겼는지로 셈: 둘 다 0',
                 g7why='판정 제외 이유: 세는 방식이 다름 — 원본 {a} = {da}, 결과 {b} = {db}. 부품이 빠진 경우는 \'사라짐\'으로 따로 판정(이번 없음)',
                 g7grp='{w} 파일의 메시 {n:,}개를 원래 부품으로 묶은 수', g7node='{w} 파일의 메시 노드 수', g7w=('원본', '결과'),
                 app='부록 · G1 범위', app_s='상한(이보다 클 수 없는 값)의 계산 설명 — 판정과 확정 최대에는 영향 없음', sample_note='공개 견본 파일 · 고객 파일 아님', a_app='부록. G1 범위'),
      'en': dict(limit='Not measured in this report: {l} — check separately if needed', nm_flow='structural/flow analysis accuracy', nm_mass='mass and inertia',
                 basis=('shape', 'names', 'hierarchy'), uses={'general': 'visualization and digital twin', 'visual': 'visualization', 'simulation': 'visualization, digital twin and robot simulation'},
                 concl={'pass': 'Pass (checked: {b}) → geometry usable for {u}', 'warn': 'Review needed (checked: {b}) → check the reasons before use', 'fail': 'Fail (checked: {b}) → check what to fix and convert again', 'ref': 'Reference result (checked: {b})'},                                                                                          
                 frac='about 1/{n}', pct='about {p}%', times='{x}×', tiny='under 1/100',
                 crit_t='{f} of the limit ≤ {t} mm', crit_r='{f} of the reference limit ≈ {m} mm',
                 crit_rs='No customer tolerance · reference = {p}% of the part with the max difference (size {L} mm, OmniMetric default limit) · the limit differs per part: {w}', w_in='all parts within their limit', w_out='some parts exceed their limit', crit_rs0='No customer tolerance set',
                 tolref='ref. ≤ approx. {m} mm', g1conf='confirmed max · same as X1 re-measurement', g1diff='confirmed max · X1 re-measurement {x} differs (check)', g1only='confirmed max',
                 g1why='G1 and G2 are reference only (no customer tolerance) — the verdict uses {rng}. With a customer tolerance, G1 is judged',
                 g6why='The visible hole count (incl. small holes) is reference only — the verdict counts closed and new holes: both 0',
                 g7why='Not judged — counted differently: original {a} = {da}, result {b} = {db}. A missing part is judged separately as \'missing\' (none here)',
                 g7grp='{n:,} meshes in the {w} file grouped into source parts', g7node='mesh nodes in the {w} file', g7w=('original', 'result'),
                 app='Appendix · G1 range', app_s='how the upper bound (cannot be larger than this) is computed — does not affect the verdict or the confirmed max', sample_note='public sample file · not a customer file', a_app='Appendix. G1 range'),
      'ja': dict(limit='本レポートでは測定しない：{l} — 必要なら別途確認', nm_flow='構造・流体解析の精度', nm_mass='質量・慣性',
                 basis=('形状', '名前', '階層'), uses={'general': '可視化・デジタルツイン', 'visual': '可視化', 'simulation': '可視化・デジタルツイン・ロボットシミュレーション'},
                 concl={'pass': '{b}の基準で合格 → {u}に使える形状', 'warn': '{b}の基準で要確認 → 判定の理由を確認してから使用', 'fail': '{b}の基準で不合格 → 修正箇所を確認して再変換', 'ref': '{b}の基準で参考結果'},
                 frac='約 1/{n}', pct='約 {p}%', times='{x} 倍', tiny='1/100 未満',
                 crit_t='基準 ≤ {t} mm の{f}', crit_r='参考基準 約 {m} mm の{f}',
                 crit_rs='お客様の許容差 未指定 · 参考基準 = 最大差の部品（寸法 {L} mm）の {p}%（OmniMetric 標準基準）· 基準は部品ごとに異なる：{w}', w_in='すべての部品が基準内', w_out='基準を超える部品あり', crit_rs0='お客様の許容差 未指定',
                 tolref='参考 ≤ 約 {m} mm', g1conf='確定最大・X1 独立再測定と同じ', g1diff='確定最大・X1 独立再測定 {x} と不一致（要確認）', g1only='確定最大',
                 g1why='G1・G2 はお客様の許容差がないため参考（判定に使わない）— 判定は {rng} の項目で行う。許容差を指定すると G1 で判定',
                 g6why='見える穴の数（小さな穴を含む）は参考 — 判定は元の穴が塞がったか・新しい穴ができたかで数える：どちらも 0',
                 g7why='判定対象外の理由：数え方が異なる — 元モデル {a} = {da}、結果 {b} = {db}。部品の欠落は「消失」として別に判定（今回なし）',
                 g7grp='{w}ファイルのメッシュ {n:,} 個を元の部品にまとめた数', g7node='{w}ファイルのメッシュノード数', g7w=('元', '結果'),
                 app='付録 · G1 の範囲', app_s='上限（これより大きくならない値）の計算の説明 — 判定と確定最大には影響しない', sample_note='公開サンプルファイル · お客様のファイルではありません', a_app='付録. G1 の範囲')}



T8 = {'ko': dict(comp_l='원본 연결 덩어리(붙은 면끼리 묶은 수 · 작은 부품 가중에만 씀 — 부품 수는 표 G7)',
                 rel='이 점의 부품(크기 {L} mm) 대비 {p}%', relmax='부품 크기 대비 비율이 가장 큰 곳',
                 src='OmniMetric 기본 기준(업계 표준 아님) — --tol-mm 으로 공차를 주면 그 값으로 판정',
                 crit_rs='고객 공차 미지정 · 참고 기준 = 그 부품 크기({L} mm)의 {p}%', crit_rw='부품마다 기준이 다름: {w} — 기준에 가장 가까운 곳도 부품 크기 대비 {q}%{at}', at='(크기 {L} mm 부품)', crit_rx='부품마다 기준이 다름: {w} — 부품 크기 대비 비율이 가장 큰 곳 {q}%{at}',
                 basis='판정 근거: {d}', all_ok='판정 항목 {ids} {n}개 모두 합격', by_flags=' — 판정({v})은 위 경고 알림에서 나옴', by_info=' — {ids} 항목이 있어도 경고 알림은 정보뿐이라 전체 판정은 합격', mix='판정 항목 {n}개 중 {c}', refs=' · 참고(판정 제외): {ids}',
                 jn={'pass_': '합격', 'pass': '합격', 'warn': '주의', 'fail': '불합격'},
                 set_tip='감축 설정은 변환 때 고른 값 — 괄호 안 감소율은 이 리포트가 두 파일의 면을 직접 세어 낸 실제 값이라 설정과 같지 않을 수 있음',
                 set_cad=' · 원본이 CAD(STEP 등)라 면이 없어 이 리포트가 직접 삼각형으로 나눠 셈(변환 도구가 나눈 면 수와 다를 수 있음)',
                 score_b='점수 계산: 지표 점수의 가중 평균(해당 없는 지표는 빼고 다시 나눔) · 가중치 {w} — 지표 뜻은 6. 용어 정의(3쪽)',
                 g6why='보이는 구멍 수(작은 구멍 포함)는 참고 — {side} {n}개 중 일부는 격자를 한 칸(약 {c} mm) 넓히면 닫히는 작은 구멍. 판정은 넓혀도 남는 구멍으로 메워짐·새 구멍을 셈: 둘 다 0. 같은 파일·같은 설정이면 같은 수(격자 계산, 무작위 없음)',
                 side=('원본', '결과'), seal_l='결재란 이름'),
      'en': dict(comp_l='Connected pieces in the original (faces that touch, grouped — used only to weight small parts; part count is G7)',
                 rel='{p}% of this point\'s part (size {L} mm)', relmax='largest share of part size',
                 src='OmniMetric default reference (not an industry standard) — pass your tolerance with --tol-mm to judge against it',
                 crit_rs='No customer tolerance · reference = {p}% of that part\'s size ({L} mm)', crit_rw='the limit differs per part: {w} — even the closest point is {q}% of its part size{at}', at=' (part size {L} mm)', crit_rx='the limit differs per part: {w} — largest share of part size {q}%{at}',
                 basis='Verdict basis: {d}', all_ok='all {n} judged items pass ({ids})', by_flags=' — the {v} verdict comes from the warnings listed above', by_info=' — the review on {ids} raised only an info note (no caution), so the overall verdict stays Pass', mix='{n} judged items: {c}', refs=' · reference only (not judged): {ids}',
                 jn={'pass_': 'pass', 'pass': 'pass', 'warn': 'review', 'fail': 'fail'},
                 set_tip='The reduction setting is the value chosen at conversion — the reduction in brackets is counted by this report from the faces of both files, so it can differ from the setting',
                 set_cad=' · the original is CAD (STEP etc.) with no faces, so this report triangulates it itself (can differ from the converter\'s face count)',
                 score_b='Score: weighted mean of the metric scores (metrics that do not apply are left out) · weights {w} — definitions in 6. Definitions (page 3)',
                 g6why='The visible hole count (incl. small holes) is reference only — some of the {n} holes in the {side} close when the grid is widened by one cell (about {c} mm). The verdict counts holes that stay open when widened: closed and new are both 0. Same files and settings give the same count (grid computation, no randomness)',
                 side=('original', 'result'), seal_l=''),
      'ja': dict(comp_l='元モデルの連結した塊（接する面をまとめた数・小さな部品の重み付けにのみ使用 — 部品数は表 G7）',
                 rel='この点の部品（寸法 {L} mm）比 {p}%', relmax='部品寸法比が最も大きい箇所',
                 src='OmniMetric 標準基準（業界標準ではありません）— --tol-mm で許容差を指定するとその値で判定',
                 crit_rs='お客様の許容差 未指定 · 参考基準 = その部品寸法（{L} mm）の {p}%', crit_rw='基準は部品ごとに異なる：{w} — 基準に最も近い箇所も部品寸法比 {q}%{at}', at='（寸法 {L} mm の部品）', crit_rx='基準は部品ごとに異なる：{w} — 部品寸法比が最も大きい箇所 {q}%{at}',
                 basis='判定の根拠：{d}', all_ok='判定項目 {ids} の {n} 項目すべて合格', by_flags=' — 判定（{v}）は上の警告から', by_info=' — {ids} の要確認は情報のみ（注意なし）のため、総合判定は合格', mix='判定項目 {n} 項目：{c}', refs=' · 参考（判定対象外）：{ids}',
                 jn={'pass_': '合格', 'pass': '合格', 'warn': '要確認', 'fail': '不合格'},
                 set_tip='削減設定は変換時に選んだ値 — 括弧内の削減率は本レポートが両ファイルの面を直接数えた実際の値のため、設定と一致しないことがある',
                 set_cad=' · 元モデルは CAD（STEP など）で面がないため、本レポートが自ら三角形に分割して数える（変換ツールの面数と異なる場合あり）',
                 score_b='スコア計算：指標スコアの加重平均（該当しない指標は除いて再計算）· 重み {w} — 指標の意味は 6. 用語の定義（3ページ）',
                 g6why='見える穴の数（小さな穴を含む）は参考 — {side}の {n} 個のうち一部は格子を 1 マス（約 {c} mm）広げると閉じる小さな穴。判定は広げても残る穴で塞がり・新しい穴を数える：どちらも 0。同じファイル・同じ設定なら同じ数（格子計算・乱数なし）',
                 side=('元モデル', '結果'), seal_l='')}

                                                                                
T10 = {'ko': dict(app_ok='측정 최대 {a}(표본 측정과 X1 독립 정밀 재측정, 두 방법 일치) — 판정 근거. {b}는 계산 예산 안에 좁히지 못한 계산 상한(안전용, 측정값 아님)이며 판정에 쓰지 않음',
                  app_ng='측정 최대 {a} — X1 독립 재측정 {x}와 다름(확인 필요, 판정 숫자로 쓰기 전 다시 잼). {b}는 계산 상한(안전용, 측정값 아님)',
                  app_done='측정 최대 {a}(표본 측정과 X1 독립 정밀 재측정, 두 방법 일치) — 판정 근거. 계산 상한 {b}까지 좁혀짐(안전용 계산 값, 측정값 아님 — 판정에 쓰지 않음)',
                  app_one='측정 최대 {a} — X1 독립 재측정 없음(두 방법 대조 전이라 판정 숫자로 쓰기 전 확인). {b}는 계산 상한(안전용, 측정값 아님)',
                  app_bd=' · 단, 고객 공차가 있으면 상한이 공차를 넘을 때 \'검토\'로 표시(엔진 TOLERANCE_BORDER)',
                  app_how='상한 계산 방법(certify.py): 원본·결과 각 표면의 삼각형마다 세 꼭짓점에서 상대 표면의 가까운 삼각형까지 거리를 float64로 재고 그중 큰 값을 그 삼각형의 상한으로 둠(점→삼각형 거리는 볼록 함수라 삼각형 안 어느 점도 이보다 멀 수 없음). 상한이 측정 최대보다 큰 삼각형만 4조각으로 나눠 다시 재는데, 한 방향 점 {n} 예산에서 멈추면 덜 좁혀진 큰 상한이 남음',
                  n0='300만 개', n1='800만 개',
                  x1how='X1(indep.py): 주 계산과 코드를 나누지 않는 별도 구현 — 다른 거리 식(평면 투영 + 모서리 선분)·다른 표본 씨앗·상대 표면 덮개 점 KD-트리로 다시 잼',
                  g1conf='측정 최대 · 두 방법 일치(X1)', g1diff='측정 최대 · X1 재측정 {x}와 다름(확인 필요)', g1only='측정 최대',
                  calc='참고 기준 {m} mm ≈ 최대 차이가 난 부품 크기 {L} mm × {p}%',
                  g4why='판정에 쓴 값: 맞춘 뒤 중심 차 {r}(대각선 1% = {d} 넘으면 불합격) · 정렬 전 이동 {s}은 {w}',
                  g4w=('축·단위를 맞추며 옮긴 양이라 판정에 안 씀', '축·단위가 그대로인데 옮겨 맞춘 양이라 \'정렬로 감춰진 이동\' 주의로 따로 봄'),
                  g4only='판정에 쓴 값: 중심 차 {r}(대각선 1% = {d} 넘으면 불합격)',
                  i1src='(기본 기준)', i1def='I1 ≥ 95 합격 · 80 이상 검토(OmniMetric 기본 기준, 업계 표준 아님 — 엔진 core.py)',
                  v1='(= 표 V1)',
                  score1='점수 계산: Σ(지표 점수 × 가중치) ÷ Σ가중치 — 항목별 점수는 3쪽 부록',
                  a_sc='부록. 점수 계산', sch=('지표', '점수', '가중치', '점수 × 가중치'), sct='합계 {w} → {s} ÷ {w} = {v} · 칸 값은 반올림해 보임', scsame='(엔진 종합 점수와 같음)', scdiff='(엔진 종합 점수 {f}와 다름 — 확인 필요)',
                  next_h='내 공차로 판정하려면:', next='--tol-mm 에 공차(mm)를 넣어 다시 실행하세요'),
       'en': dict(app_ok='Measured max {a} (sampling and the X1 independent precise re-measurement, two methods agree) — basis of the verdict. {b} is a computed upper bound not narrowed within the compute budget (a safety value, not a measurement) and is not used for the verdict',
                  app_ng='Measured max {a} — differs from the X1 re-measurement {x} (check; re-measure before using it as a verdict number). {b} is a computed upper bound (a safety value, not a measurement)',
                  app_done='Measured max {a} (sampling and the X1 independent precise re-measurement, two methods agree) — basis of the verdict. The computed upper bound was narrowed to {b} (a safety value, not a measurement — not used for the verdict)',
                  app_one='Measured max {a} — no X1 re-measurement (not yet cross-checked by a second method; confirm before using it as a verdict number). {b} is a computed upper bound (a safety value, not a measurement)',
                  app_bd=' · note: with a customer tolerance, an upper bound above the tolerance is shown as \'review\' (engine TOLERANCE_BORDER)',
                  app_how='How the upper bound is computed (certify.py): for every triangle of each surface, the distance from its three vertices to the nearest triangles of the other surface is computed in float64 and the largest is that triangle\'s bound (point-to-triangle distance is convex, so no point inside the triangle can be farther). Only triangles whose bound exceeds the measured max are split into 4 and re-measured; when the budget of {n} points per direction runs out, a loose large bound remains',
                  n0='3 million', n1='8 million',
                  x1how='X1 (indep.py): a separate implementation that shares no code with the main calculation — a different distance formula (plane projection + edge segments), a different sample seed and a KD-tree over cover points of the other surface',
                  g1conf='measured max · two methods agree (X1)', g1diff='measured max · X1 re-measurement {x} differs (check)', g1only='measured max',
                  calc='reference {m} mm ≈ size of the part with the max difference {L} mm × {p}%',
                  g4why='Value used for the verdict: center distance after alignment {r} (fail above 1% of diagonal = {d}) · the pre-alignment shift {s} is {w}',
                  g4w=('the move made while matching axis/unit, not used for the verdict', 'a move with unchanged axis/unit, so it is checked separately as a \'shift hidden by alignment\' review'),
                  g4only='Value used for the verdict: center distance {r} (fail above 1% of diagonal = {d})',
                  i1src='(default)', i1def='I1 ≥ 95 pass · 80 or more review (OmniMetric default limit, not an industry standard — engine core.py)',
                  v1='(= table V1)',
                  score1='Score: Σ(metric score × weight) ÷ Σweights — per-metric scores in the appendix on page 3',
                  a_sc='Appendix. Score calculation', sch=('Metric', 'Score', 'Weight', 'Score × weight'), sct='Total {w} → {s} ÷ {w} = {v} · cell values are rounded', scsame='(same as the engine overall score)', scdiff='(differs from the engine overall score {f} — check)',
                  next_h='To judge against your own tolerance:', next='run again with --tol-mm (your tolerance in mm)'),
       'ja': dict(app_ok='実測最大 {a}（サンプル測定と X1 独立精密再測定、2方式一致）— 判定の根拠。{b} は計算予算内に絞り切れなかった計算上限（安全用・測定値ではない）で、判定には使わない',
                  app_ng='実測最大 {a} — X1 独立再測定 {x} と不一致（要確認・判定に使う前に再測定）。{b} は計算上限（安全用・測定値ではない）',
                  app_done='実測最大 {a}（サンプル測定と X1 独立精密再測定、2方式一致）— 判定の根拠。計算上限は {b} まで絞り込み済み（安全用の計算値・測定値ではない — 判定には使わない）',
                  app_one='実測最大 {a} — X1 独立再測定なし（2方式の照合前のため判定に使う前に確認）。{b} は計算上限（安全用・測定値ではない）',
                  app_bd='・ただしお客様の許容差がある場合、上限が許容差を超えると「要確認」と表示（エンジン TOLERANCE_BORDER）',
                  app_how='上限の計算方法（certify.py）：両表面の三角形ごとに、3頂点から相手表面の近い三角形までの距離を float64 で測り、その最大をその三角形の上限とする（点と三角形の距離は凸関数のため、三角形内のどの点もこれより遠くならない）。上限が実測最大より大きい三角形だけを4分割して測り直し、片方向 {n} 点の予算で止まると絞り切れない大きな上限が残る',
                  n0='300万', n1='800万',
                  x1how='X1（indep.py）：主計算とコードを共有しない別実装 — 別の距離式（平面投影＋辺の線分）・別のサンプル乱数種・相手表面のカバー点 KD ツリーで再測定',
                  g1conf='実測最大・2方式一致', g1diff='実測最大・X1 再測定 {x} と不一致（要確認）', g1only='実測最大',
                  calc='参考基準 {m} mm ≈ 最大差の部品 {L} mm × {p}%',
                  g4why='判定に使った値：合わせた後の中心差 {r}（対角線の1% = {d} 超で不合格）・合わせる前の移動 {s} は{w}',
                  g4w=('軸・単位合わせの移動で判定外', '軸・単位はそのままで移動して合わせたため「位置合わせで隠れた移動」として別に要注意'),
                  g4only='判定に使った値：中心差 {r}（対角線の1% = {d} を超えると不合格）',
                  i1src='（社内基準）', i1def='I1 ≥ 95 合格・80 以上 要確認（OmniMetric 標準基準、業界標準ではない — エンジン core.py）',
                  v1='（= 表の V1）',
                  score1='スコア計算：Σ（スコア × 重み）÷ Σ重み — 内訳は3ページの付録',
                  a_sc='付録. スコア計算', sch=('指標', 'スコア', '重み', 'スコア × 重み'), sct='合計 {w} → {s} ÷ {w} = {v}・表の値は四捨五入表示', scsame='（エンジンの総合スコアと同じ）', scdiff='（エンジンの総合スコア {f} と不一致 — 要確認）',
                  next_h='ご自身の許容差で判定するには：', next='--tol-mm に許容差（mm）を指定して再実行してください')}


# 0.1.1: 웹 체험 화면(HF Space 등)에서 만든 리포트 — 명령줄 옵션(--tol-mm) 안내 대신 웹에 맞는 문장.
# 웹 화면이 명령을 부를 때 환경 변수 OMNIMETRIC_CONTEXT=web 을 준다. 판정·report.json 그대로(HTML 문장만).
WEB = {'ko': dict(next_h='내 공차로 판정하려면:', next='이 웹 체험은 기본 기준으로만 판정합니다. 공차(mm)를 넣어 판정하려면 패키지를 설치해 내 컴퓨터에서 실행하세요(pip install pm-omnimetric).',
                  src='OmniMetric 기본 기준(업계 표준 아님) — 내 공차 판정은 설치형 패키지에서'),
       'en': dict(next_h='To judge against your own tolerance:', next='this web demo judges with the default reference only. Install the package and run it on your computer to give a tolerance in mm (pip install pm-omnimetric).',
                  src='OmniMetric default reference (not an industry standard) — your own tolerance can be set in the installed package'),
       'ja': dict(next_h='ご自身の許容差で判定するには：', next='この Web 体験は標準基準でのみ判定します。許容差（mm）で判定するにはパッケージをインストールしてお使いのPCで実行してください（pip install pm-omnimetric）。',
                  src='OmniMetric 標準基準（業界標準ではありません）— ご自身の許容差はインストール版で指定できます')}


def _web():
    import os
    return os.environ.get('OMNIMETRIC_CONTEXT', '').strip().lower() == 'web'


def rel_point(r):
    """부품 크기 대비 비율이 가장 큰 표본 점(엔진 core: hd_rel = max(dab/La, dba/Lb) = inputs.studio_tol.max_pct_part).
    원본 표본 쪽에서 그 값이 나오면 그 점의 부품 크기(mm)를 돌려줌. 결과 표본 쪽이면(크기 자료 없음) None — 지어내지 않음."""
    um = r.get('unit_m'); q = ((r.get('inputs') or {}).get('studio_tol') or {}).get('max_pct_part')
    E = r.get('_err') or {}; d, La = E.get('dab'), E.get('La')
    if q is None or um is None or d is None or La is None or not len(d): return None
    ea = np.asarray(d, float) / np.asarray(La, float); i = int(np.argmax(ea))
    if abs(100 * float(ea[i]) - q) > 1e-9 * max(1.0, q): return None
    return dict(L=1000 * float(La[i]) * um, q=q)


def _frac(x, L):
    if x is None: return ''
    if x < 0.01: return L['tiny']
    if x < 0.5: return L['frac'].format(n=max(2, round(1 / x)))
    if x < 1: return L['pct'].format(p=f'{100 * x:.0f}')
    return L['times'].format(x=f'{x:.1f}')


def _mmf(v): return f'{v:.2f}' if v >= 0.1 else (f'{v:.3f}' if v >= 0.001 else f'{v:.2g}')


def ref_limit(r):
    """G1 기준(엔진 값으로): 고객 공차가 있으면 그 mm. 없으면 Studio 품질 기준(부품 크기의 0.5%, 엔진 inputs.studio_tol)을
    최대 차이가 난 표본 점의 부품 크기(엔진 _err.La)로 mm 환산. 비율 = 최대 차이(G1) / 그 기준. 표본 최대가 G1과 10% 넘게 다르면 mm는 안 씀."""
    um = r.get('unit_m'); mx = r['metrics']['2_max_shape_error']; tl = (r.get('tolerance') or {}).get('tol_mm')
    vmm = None if um is None else 1000 * mx['value'] * um
    if tl: return dict(kind='tol', lim=float(tl), ratio=None if vmm is None else vmm / float(tl))
    st = (r.get('inputs') or {}).get('studio_tol') or {}; p, q = st.get('limit_pct_part'), st.get('max_pct_part')
    if not p or q is None: return None
    E = r.get('_err') or {}; d, La = E.get('dab'), E.get('La'); L = None
    if d is not None and La is not None and vmm is not None and len(d):
        d = np.asarray(d, float); i = int(np.argmax(d)); dm = 1000 * float(d[i]) * um
        if abs(dm - vmm) <= 0.1 * vmm + 1e-12: L = 1000 * float(np.asarray(La, float)[i]) * um
    lim = None if L is None else L * p / 100
    return dict(kind='ref', p=p, L=L, lim=lim, ratio=(vmm / lim) if lim else None, within=st.get('within'))


SYM = {'pass_': '✓', 'pass': '✓', 'warn': '△', 'fail': '✕', 'ref': '–'}
MON = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
X0, X1_ = '<!--x-->', '<!--/x-->'


def _txt(s):
    return html.unescape(re.sub(r'<[^>]+>', ' ', s)).strip()


def _date(d, lg):
    m = re.fullmatch(r'(\d{4})-(\d\d)-(\d\d)', d or '')
    if not m: return d
    y, mo, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f'{y}年{mo}月{dd}日' if lg == 'ja' else (f'{dd} {MON[mo - 1]} {y}' if lg == 'en' else d)


def part_rows(r):
    """부품(연결된 덩어리)별 최대 차이 — 원본 표면 표본 점(_err.Pa·dab, 부품 크기 La). 판정에는 쓰지 않는 참고 값."""
    E = r.get('_err') or {}; um = r.get('unit_m')
    d, Lp, Pa = E.get('dab'), E.get('La'), E.get('Pa')
    if d is None or um is None or Pa is None: return []
    from scipy.spatial import cKDTree
    Pa = np.asarray(Pa, float); d = np.asarray(d, float); Lp = None if Lp is None else np.asarray(Lp, float)
    exact = E.get('comp') is not None                                                          
    if exact: La = np.asarray(E['comp']).astype(int)
    elif E.get('VA') is not None and E.get('FA') is not None:                                            
        import scipy.sparse as sp, scipy.sparse.csgraph as cg
        from . import geom as G
        V = np.asarray(E['VA']); Fw = G.clean(V, np.asarray(E['FA']))[1]; n = len(V)
        ed = np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]])
        lab = cg.connected_components(sp.coo_matrix((np.ones(len(ed)), (ed[:, 0], ed[:, 1])), shape=(n, n)), directed=False)[1]
        La = lab[cKDTree(V).query(Pa, workers=-1)[1]]
    else: return []
    cp = r.get('collapsed_parts') or {}; tree = cKDTree(Pa); bad = {}
    for k, v in cp.items():                                                                       
        try: c = int(k) if exact else int(La[tree.query(np.asarray(v['center'], float))[1]])                                                                    
        except (TypeError, ValueError): continue
        bad[c] = v
    worst = r['metrics']['2_max_shape_error'].get('worst_part') if exact else None
    lv = {f['code']: f['level'] for f in r['flags']}
    out = []
    for c in np.unique(La):
        sel = La == c; v = bad.get(int(c)) or {}
        st = 'fail' if v.get('kind') in ('사라짐', '붕괴') else ('warn' if (worst is not None and int(c) == int(worst) and lv.get('LOW_HAUSDORFF') == '주의') else 'ref')
        out.append(dict(id=int(c), name=str(v.get('part') or f'#{int(c)}'), mm=round(1000 * float(d[sel].max()) * um, 3),
                        pct=None if Lp is None else round(100 * float((d[sel] / Lp[sel]).max()), 3), n=int(sel.sum()), st=st,
                        kind=v.get('kind'), center=v.get('center'), worst=worst is not None and int(c) == int(worst)))
    out.sort(key=lambda p: (p['kind'] != '사라짐', -p['mm'], p['id']))   # I-227: 빠진 부품은 거리 0 → 맨 위로
    return out


def _measured(r, T):
    M = T['m']; m = r['metrics']; got = [M['shape']]
    if r.get('size_check') or r.get('position'): got.append(M['size'])
    if r.get('topology'): got.append(M['holes'])
    if (r.get('structure') or {}).get('parts'): got.append(M['parts'])
    for k in ('names', 'hierarchy', 'attributes', 'uv', 'materials', 'instances'):
        it = ((r.get('info') or {}).get('items') or {}).get(k) or {}
        if it.get('keep') is not None: got.append(M[k])
    if (m.get('6_shape_visual') or {}).get('score') is not None: got.append(M['visual'])
    if (m.get('7_texture_visual') or {}).get('score') is not None: got.append(M['color'])
    ms = r.get('mass') or {}
    if ms and not ms.get('skipped_open') and ms.get('closed_orig') and ms.get('closed_result'): got.append(M['mass'])
    if r.get('physics'): got.append(M['physics'])
    no = list(T['nm_always']) + ([] if r.get('physics') else [T7[next(k for k, v in TXT.items() if v is T)]['nm_mass']]) + ([] if (m.get('7_texture_visual') or {}).get('score') is not None else [T['nm_color']])
    return got, no


REFNOTE = {'ko': "참고 기준 — 합격·불합격 선이 아닙니다. 넘은 부품은 '정보'로 적고, 부품 크기의 약 2.4%부터 '검토'입니다.",
           'en': 'Reference only — not a pass/fail line. A part above it is noted as Info; review starts at about 2.4% of part size.',
           'ja': '参考基準 — 合否の線ではありません。超えた部品は「情報」として記載し、部品寸法の約2.4%から「要確認」です。'}   # 0.2.0 (core.py LOW_HAUSDORFF: about 2.4%)


def apply(t, r, lg, sample_id=None, setting=None, unset='—', jw=None):
    T = TXT[lg]; e = html.escape; sep = ', ' if lg == 'en' else '・' if lg == 'ja' else '·'
    um = r.get('unit_m'); mx = r['metrics']['2_max_shape_error']

    vm = re.search(r"<div id=verdict-line class='vline v-(\w+)'><b class=vword[^>]*>([^<]*)</b><span class=vreason>(.*?)</span></div>", t, re.S)
    vk, vword, vreason = (vm.group(1), vm.group(2), vm.group(3)) if vm else ('ref', '', '')
    date = (re.search(r'<dd>(\d{4}-\d\d-\d\d)</dd>', t) or [None, ''])[1]
    eng = (re.search(r"<dd class=om-id>([^<]*)</dd>", t) or [None, ''])[1]
    title = (re.search(r"<div class='om-title'>([^<]*)</div>", t) or [None, ''])[1]
    sub = (re.search(r"<div class='om-sub'>([^<]*)</div>", t) or [None, ''])[1]
    draft = re.search(r"<span class='om-j om-j--ref'>([^<]*)</span></dd>", t)

    if sample_id and draft:
        t = t.replace(draft.group(0), f"<span class='om-j om-j--ref'>{e(T['sample'].format(s=sample_id))}</span> <span class='s om-sample'>{X0}{T7[lg]['sample_note']}{X1_}</span></dd>", 1)
    no_txt = e(T['sample'].format(s=sample_id)) if sample_id else (draft.group(1) if draft else (re.search(r"<dd><span class=om-id>([^<]*)</span>", t) or [None, ''])[1])
    is_draft = bool(draft)

    if title and ' — ' in title:
        a, b = title.split(' — ', 1)
        t = t.replace(f"<div class='om-title'>{title}</div>", f"<div class='om-title'><span class=nw>{a}</span> <span class=nw>— {b}</span></div>", 1)

    got, no = _measured(r, T)
    t = re.sub(r"(<div class='om-chk[^']*'><b>[^<]*</b>)<span>[^<]*</span>",
               lambda m: m.group(1) + f"<span>{T['meas']}: {sep.join(got)}</span><span>{T['nomeas']}: {sep.join(no)}</span>", t, count=1)

    pur = T['purpose'].get(r.get('preset'), T['purpose']['general'])
    L7 = T7[lg]; RL = ref_limit(r); L10 = dict(T10[lg], **(WEB[lg] if _web() else {})); rw10 = ''
    limit = L7['limit'].format(l={'ko': ', ', 'en': ', ', 'ja': '、'}[lg].join([L7['nm_flow']] + ([] if r.get('physics') else [L7['nm_mass']])))                                          
    it7 = (r.get('info') or {}).get('items') or {}
    bas = [L7['basis'][0]] + [L7['basis'][i] for i, k in ((1, 'names'), (2, 'hierarchy')) if (it7.get(k) or {}).get('keep') is not None]
    concl = L7['concl'].get(vk, L7['concl']['ref']).format(b=sep.join(bas), u=L7['uses'].get(r.get('preset'), L7['uses']['general']))
    t = re.sub(r"(<div id=verdict-line class='vline v-\w+'>.*?</div>)", lambda m: m.group(1) + f"<p class=hero-limit>{X0}{limit}{X1_}</p><p class=hero-purpose>{X0}<b>{concl}</b>{X1_} · {pur}</p>", t, count=1, flags=re.S)

    tl = (r.get('tolerance') or {}).get('tol_mm'); stl = (r.get('inputs') or {}).get('studio_tol') or {}
    Lf = lambda v: f'{v:.0f}' if v >= 10 else _mmf(v)
    L8 = dict(T8[lg], **({'src': WEB[lg]['src']} if _web() else {})); RP = rel_point(r); q8 = ((r.get('inputs') or {}).get('studio_tol') or {}).get('max_pct_part')
    if RL and RL['kind'] == 'tol': crit = L7['crit_t'].format(t=f"{RL['lim']:g}", f=_frac(RL['ratio'], L7)) if RL['ratio'] is not None else T['crit_tol'].format(t=f'{tl:g}')                                                                                                                     
    elif RL and RL['lim'] is not None:                                                                               
        same8 = bool(RP) and abs(RP['L'] - RL['L']) <= 1e-6 * RL['L']                                            
        rw = '' if q8 is None or same8 else L8['crit_rw' if RL['within'] else 'crit_rx'].format(w=L7['w_in'] if RL['within'] else L7['w_out'], q=f'{q8:.3f}', at=L8['at'].format(L=Lf(RP['L'])) if RP else '')
        crit = (L7['crit_r'].format(m=_mmf(RL['lim']), f=_frac(RL['ratio'], L7)) + f"<br><span class=s>{L8['crit_rs'].format(L=Lf(RL['L']), p=format(RL['p'], 'g'))} · {L8['src']}</span>" + f"<br><span class='s om-refnote' style='font-weight:600;color:#1f2a44'>{REFNOTE.get(lg, '')}</span>"
                )
        rw10 = rw                                                                           
    elif RL: crit = T['crit_ref'].format(p=format(RL['p'], 'g')) + f"<br><span class=s>{L7['crit_rs0']} · {L8['src']}</span>" + f"<br><span class='s om-refnote' style='font-weight:600;color:#1f2a44'>{REFNOTE.get(lg, '')}</span>"   # 0.2.0: why a pass can sit above the reference                                                
    else: crit = T['crit_none']

    vmm8 = None if um is None else 1000 * mx['value'] * um
    if RL and RL['kind'] == 'ref' and RL.get('L') and vmm8 is not None:
        _p8 = '%.3f' % (100 * vmm8 / RL['L'])                                        
        rel8 = f"{X0}{e(L8['rel'].format(L=Lf(RL['L']), p=_p8))}{X1_}"
        t = re.sub(r"(<div class=hero-max><span class=lab>[^<]*</span><b>[^<]*</b><span class=s>)[^<]*(</span>)", lambda m: m.group(1) + rel8 + m.group(2), t, count=1)
    else:
        t = re.sub(r"(<div class=hero-max><span class=lab>[^<]*</span><b>[^<]*</b><span class=s>)[^<\d]*([\d.]+%)[^<]*(</span>)", lambda m: m.group(1) + f"{X0}{e(L8['relmax'])}{X1_} " + m.group(2) + m.group(3), t, count=1)
    vmm = None if um is None else 1000 * mx['value'] * um
    paper = f"<span class=hero-paper>{T['paper']}</span>" if vmm is not None and vmm < 0.1 else ''
    t = re.sub(r"(<div class=hero-max>.*?)(</div>)", lambda m: m.group(1) + f"{X0}<span class=hero-crit>{crit}</span>{paper}{X1_}" + m.group(2), t, count=1, flags=re.S)

    sc = re.search(r"<div class=hero-score>.*?</div>", t, re.S)
    if sc:
        t = t.replace(sc.group(0), '', 1)
        t = t.replace("<p class='s hero-note' data-om-def=rule>", sc.group(0).replace(' data-om-count', '') + "<p class='s hero-note' data-om-def=rule>", 1)

    moved = []
    if rw10: moved.append(f"<p class=s>{X0}{rw10}{X1_}</p>")                                      
    _op = str(((r.get('inputs') or {}).get('original') or {}).get('path') or '').lower()
    set_tip = L8['set_tip'] + (L8['set_cad'] if _op.endswith(('.step', '.stp', '.igs', '.iges')) else '')                                                           
    kpi = re.search(r"<div class='grid kpi'>(.*?)</div>\s*(?=<div class=hero-score>|<p class='s hero-note')", t, re.S)
    if kpi:
        cells = re.findall(r"<div>.*?</div>", kpi.group(1), re.S); keep = []
        for c in cells:
            uq = re.findall(r"<br><span class=s>[^<]*</span>", c)
            if len(cells) == 4 and c is cells[-1]: moved.append(c); continue
            if len(cells) == 4 and c is cells[2]:                                                                                                                    
                moved.append(re.sub(r"^<div>[^<]*<br>", f"<div>{X0}{e(L8['comp_l'])}{X1_}<br>", c, count=1)); continue
            for u in uq: c = c.replace(u, ''); moved.append(f"<div>{u[4:]}</div>")
            keep.append(c)
        if setting is not None and len(keep) >= 2:
            keep[1] = re.sub(r"</b> \(", lambda m: f"</b> {X0}<span class='s om-settip' tabindex=0 data-om-tip=\"{e(set_tip)}\" title=\"{e(set_tip)}\">{e(T['setting'].format(p=f'{setting:g}').rstrip(' →'))} ⓘ →</span>{X1_} (", keep[1], count=1)
        t = t.replace(kpi.group(0), "<div class='grid kpi'>" + '\n'.join(keep) + "</div>", 1)
    hn = re.search(r"<p class='s hero-note' data-om-def=rule>(.*?)</p>", t, re.S)
    rule_txt = ''
    if hn:
        t = t.replace(hn.group(0), '', 1); moved.append(f"<p class=s data-om-def=rule>{hn.group(1)}</p>"); rule_txt = hn.group(1).split('<br>')[0]

    ROW = re.compile(r"<tr class=j-(\w+)><td class=om-id>(\w+)</td><td>(.*?)</td><td class=num>(.*?)</td><td class=num>(.*?)</td><td class=num>(.*?)</td><td class=num>(.*?)</td><td><b class='om-j om-j--\w+'>([^<]*)</b></td></tr>", re.S)

    g0 = re.search(r"<tr class=g1note><td></td><td colspan=6>(.*?)</td></tr>", t, re.S); undone = g0.group(1) if g0 else ''
    if g0: t = t.replace(g0.group(0), '', 1)
    mc = r.get('max_check') or {}; rids = [m.group(2) for m in ROW.finditer(t)]; notes = {}; app = []
    jr = list(dict((m.group(2), m.group(1)) for m in ROW.finditer(t)).items())                                         
    jids = [k for k, j in jr if j != 'ref']; rids_ref = [k for k, j in jr if j == 'ref']
    tp = r.get('topology') or {}; stc = r.get('structure') or {}
    al10 = r.get('alignment') or {}
    mm10 = lambda x: f"{1000 * x * um:.3f} mm" if um is not None else f"{x:.4g}"
    def fix7(m):
        j, rid, it, me, nm_, dv, tl_, J = m.groups(); row = m.group(0)
        if rid == 'G1':
            v = re.match(r'\s*([^<]+)', me).group(1).strip(); rg = re.search(r"<br><span class=s>([^<]*)</span>", me); me2 = me
            if mc.get('value') is not None and mc.get('main') is not None:
                ok = bool(mc.get('agree')) and abs(mc['value'] - mc['main']) <= (mc.get('tol') or 0)
                conf = L10['g1conf'] if ok else L10['g1diff'].format(v=v, x=f"{1000 * mc['value'] * um:.3f} mm" if um is not None else f"{mc['value']:.4g}")
            else: conf = L10['g1only']
            if rg: me2 = me2.replace(rg.group(0), '', 1); app.append(rg.group(1))
            row = row.replace(f"<td class=num>{me}</td>", f"<td class=num>{me2}<br><span class=s>{X0}{conf}{X1_}</span></td>", 1)
            if RL and RL['kind'] == 'ref' and RL['lim'] is not None:
                row = row.replace(f"<td class=num>{tl_}</td><td><b", f"<td class=num>{tl_}<br><span class=s>{X0}{L7['tolref'].format(m=_mmf(RL['lim']))}{X1_}</span></td><td><b", 1)
            if j == 'ref' and not (RL and RL['kind'] == 'tol'):
                notes['G1'] = L7['g1why'].format(rng=sep.join(jids) if jids else 'G3 ~ ' + ('X1' if 'X1' in rids else rids[-1]))
        if rid == 'G6' and tp and not int(tp.get('closed') or 0) and not int(tp.get('new') or 0) and tp['orig']['tunnels'] != tp['result']['tunnels']:

            a6, b6 = tp['orig']['tunnels'], tp['result']['tunnels']; s6 = 0 if a6 > b6 else 1
            notes['G6'] = L8['g6why'].format(side=L8['side'][s6], n=max(a6, b6), c=f"{1000 * tp['cell'] * um:.1f}") if tp.get('cell') and um is not None and not any((tp.get('border') or {}).values()) else L7['g6why']
        if rid == 'G7' and j == 'ref' and stc.get('parts'):
            sp, raw = stc['parts'], stc.get('parts_raw') or stc['parts']
            dsc = [(L7['g7grp'] if raw[i] != sp[i] else L7['g7node']).format(w=L7['g7w'][i], n=raw[i]) for i in (0, 1)]
            notes['G7'] = L7['g7why'].format(a=sp[0], b=sp[1], da=dsc[0], db=dsc[1])
        if rid == 'G4' and al10.get('applied') and al10.get('residual') is not None:                                                                     
            same_ax = al10.get('axis') == '그대로' and al10.get('unit_scale') == 1.0                                                    
            notes['G4'] = L10['g4why'].format(r=mm10(al10['residual']), d=mm10(0.01 * r['evidence']['diag']), s=mm10(al10['shift_len']), w=L10['g4w'][1 if same_ax else 0])
        if rid == 'I1' and '95' in tl_:                                             
            row = row.replace(f"<td class=num>{tl_}</td><td><b", f"<td class=num>{tl_} <span class='s nw'>{X0}{L10['i1src']}{X1_}</span></td><td><b", 1)
        return row + (f"<tr class=g1note><td></td><td colspan=6>{X0}{notes[rid]}{X1_}</td></tr>" if rid in notes else '')
    t = ROW.sub(fix7, t)

    app_txt = app_how = ''
    ab = re.match(r'\s*\S+\s+(.+?)\s*[~–～]\s*(.+?)\s*$', app[0]) if app else None                                                     
    if ab:
        a10, b10 = ab.group(1), ab.group(2)
        if re.search(r'\d$', a10) and re.search(r'\d mm$', b10): a10 += ' mm'
        cr = r.get('certified') or {}; tl10 = r.get('tolerance') or {}
        ok10 = mc.get('value') is not None and mc.get('main') is not None and bool(mc.get('agree')) and abs(mc['value'] - mc['main']) <= (mc.get('tol') or 0)
        k10 = ('app_done' if cr.get('done') else 'app_ok') if ok10 else ('app_ng' if mc.get('value') is not None else 'app_one')
        xv = '' if mc.get('value') is None else (f"{1000 * mc['value'] * um:.3f} mm" if um is not None else f"{mc['value']:.4g}")
        app_txt = X0 + L10[k10].format(a=X1_ + a10 + X0, b=X1_ + b10 + X0, x=xv) + (L10['app_bd'] if tl10.get('border') else '') + X1_                            
        app_how = X0 + e(L10['app_how'].format(n=L10['n1' if tl10.get('tol_mm') else 'n0'])) + ('<br>' + e(L10['x1how']) if mc.get('value') is not None else '') + X1_
        t = re.sub(r"(<section class=p1b>.*?)(</section>)", lambda m: m.group(1) + f"<p class='s g1app' data-v=e>{X0}<b>{L7['app']}</b>{X1_} {app_txt}<br>{app_how}</p>" + m.group(2), t, count=1, flags=re.S)
    rows = [m.groups() for m in ROW.finditer(t)]
    g1note = (re.search(r"<tr class=g1note><td></td><td colspan=6>(.*?)</td></tr>", t, re.S) or [None, ''])[1]

    def rowattr(m):
        rid = m.group(2); h = HOW[lg].get(rid, ''); cell = m.group(4)
        mm = re.match(r'\s*([\d.]+) mm', cell)
        dm = f" data-mm={mm.group(1)}" if mm and rid in ('G1', 'G2', 'X1') else ''
        out = m.group(0).replace(f"<tr class=j-{m.group(1)}>", f"<tr class=j-{m.group(1)} data-rid={rid}{dm}>", 1)
        return out.replace(f"<td class=num>{cell}</td>", f"<td class=num data-om-tip=\"{e(h)}\">{cell}</td>", 1) if h else out
    t = ROW.sub(rowattr, t)

    basis = ''
    if jids:
        cnt = {}
        for jj in ('fail', 'warn', 'pass', 'pass_'):                                          
            for k, j in jr:
                if j == jj: cnt.setdefault(L8['jn'].get(j, j), []).append(k)
        if all(j in ('pass', 'pass_') for k, j in jr if j != 'ref'): d8 = L8['all_ok'].format(ids=sep.join(jids), n=len(jids))
        else: d8 = L8['mix'].format(n=len(jids), c=' · '.join(f"{w} {len(v)} ({sep.join(v)})" for w, v in cnt.items()))
        if r.get('verdict') in ('검토', '불합격') and all(j in ('pass', 'pass_') for k, j in jr if j != 'ref'):
            d8 += L8['by_flags'].format(v={'ko': r['verdict'], 'en': {'검토': 'Review', '불합격': 'Fail'}[r['verdict']], 'ja': {'검토': '要確認', '불합격': '不合格'}[r['verdict']]}[lg])
        elif r.get('verdict') == '합격' and any(j == 'warn' for k, j in jr):   # I-224: 큰 글씨 '합격·주의 없음'과 근거 줄 '검토 1'이 엇갈려 보이던 것
            d8 += L8['by_info'].format(ids=sep.join(k for k, j in jr if j == 'warn'))
        basis = L8['basis'].format(d=d8) + (L8['refs'].format(ids=sep.join(rids_ref)) if rids_ref else '')
        t = t.replace("<p class=hero-limit>", f"<p class=hero-basis>{X0}{e(basis)}{X1_}</p><p class=hero-limit>", 1)

    P = part_rows(r); hot = r.get('hotspots') or []
    def scene_of(p):
        if not hot or not p.get('center'): return None
        c = np.asarray(p['center'], float); dd = [float(np.linalg.norm(np.asarray(h['pos']) - c)) for h in hot[:3]]
        return int(np.argmin(dd)) if dd else None
    prow = ''.join(f"<tr data-j={p['st']} data-mm={p['mm']:.3f}" + (f" data-scene={scene_of(p)}" if scene_of(p) is not None else '') +
                   f"><td class=num>{i + 1}</td><td>{e(p['name'])}" + (f" <span class=s>({T['g1here']})</span>" if p['worst'] else '') +
                   (f"</td><td class=num><b>{T['miss']}</b>" if p.get('kind') == '사라짐' else f"</td><td class=num>{p['mm']:.3f} mm" + (f"<br><span class=s>{T['rel'].format(p['pct'])}</span>" if p.get('pct') is not None else '')) + f"</td><td class=num>{p['n']:,}</td><td><b class='om-j om-j--{p['st']}'>{SYM[p['st']]} {T['st'][p['st']]}</b></td></tr>" for i, p in enumerate(P))
    parts_sec = (f"<section class=parts data-v=e><h3>{T['parts']}</h3><p class=s>{T['parts_s']}</p>"
                 f"<div class=om-ctl><label><input type=checkbox data-om-only> {T['only']}</label> <button type=button class=om-btn data-om-sort>{T['sort']} ↕</button> "
                 f"<button type=button class=om-btn data-om-csv>{T['csv']}</button></div>"
                 + (f"<table class='ind ptab'><thead><tr>{''.join(f'<th>{x}</th>' for x in T['ph'])}</tr></thead><tbody>{X0}{prow}{X1_}</tbody></table>" if P else f"<p class=s>{T['noparts']}</p>")
                 + "</section>")
    fx = []
    _der = any(f.get('derived') and f['code'] in ('MISSING', 'COLLAPSE') for f in r['flags'])                                           
    for v in ([] if _der else (r.get('collapsed_parts') or {}).values()):
        code = 'MISSING' if v.get('kind') == '사라짐' else 'COLLAPSE'
        kind = v.get('kind', '') if lg == 'ko' else _i18n()['run'][lg]['kind'].get(KIND_KEY.get(v.get('kind')), v.get('kind'))
        fx.append((f"{e(str(v.get('part') or ''))} <span class=s>({e(kind)})</span>", where_html(v, lg, e), FIX[lg][code]))
    rs = re.search(r"<section class=reasons><h3>[^<]*</h3><ul>(.*?)</ul>", t, re.S)
    lis = re.findall(r"<li>(.*?)</li>", rs.group(1), re.S) if rs else []
    flg = [f for f in r['flags'] if f['level'] in ('치명', '주의')]
    _top, _rest = flag_order(r['flags'])
    for i, f in enumerate(_top + _rest):                                             
        if f['level'] in ('치명', '주의') and not f.get('derived') and i < len(lis) and not (f['code'] in ('MISSING', 'COLLAPSE') and r.get('collapsed_parts')):
            fx.append((e(f['code']), lis[i], FIX[lg].get(f['code'], FIX[lg]['_'])))
    fix_sec = (f"<section class=fix data-v=e><h3>{T['fix']}</h3>" +
               (f"<table class=ftab><thead><tr>{''.join(f'<th>{x}</th>' for x in T['fixh'])}</tr></thead><tbody>" +
                ''.join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in fx) + "</tbody></table>" if fx and flg else f"<p>{T['nofix']}</p>") + "</section>")
    eng_head = (f"<section class=eng-head data-v=e><h3>{T['eng']}</h3><p class=s>{T['eng_s']}</p>"
                f"<p class=eng-verdict><b class='om-j om-j--{vk}'>{vword}</b> <span>{vreason}</span></p>"
                f"<div class=om-ctl><label>{T['mytol']} <input type=number min=0 step=0.001 inputmode=decimal data-om-mytol data-res=\"{e(T['mytol_res'])}\" data-none=\"{e(T['mytol_none'])}\" aria-label=\"{T['mytol']}\"> {T['mytol_u']}</label> <b class=om-mytol-res aria-live=polite></b></div>"
                f"<p class='s om-mynote'>{T['mytol_note']}</p>"
                f"<h4>{T['cond']}</h4><div class='grid kpi eng-kpi'>{''.join(x for x in moved if x.startswith('<div>'))}</div>{''.join(x for x in moved if x.startswith('<p'))}</section>")

    def ja_sym(j): return SYM.get(j, '–')
    nwj = lambda s_: ' / '.join(f'<span class=nw>{x}</span>' for x in s_.split(' / ')) if ' / ' in s_ and '<' not in s_ else s_
    atr = ''.join(f"<tr><td>{rid}</td><td>{it}</td><td class=num>{me}</td><td class=num>{nm}</td><td class=num>{dv}</td><td class=num>{nwj(tl_)}</td>"
                  f"<td class=aj><b>{X0}{ja_sym(j)}{X1_} {J}</b></td></tr>" + (f"<tr class=anote><td></td><td colspan=6>{X0}{notes[rid]}{X1_}</td></tr>" if rid in notes else '')
                  for j, rid, it, me, nm, dv, tl_, J in rows)
    head = re.search(r"<table class=ind[^>]*>(?:<colgroup>.*?</colgroup>)?<thead><tr>(.*?)</tr></thead>", t, re.S)
    g1 = next((x for x in rows if x[1] == 'G1'), None)
    g1v = re.match(r'\s*([^<]+)', g1[3]).group(1).strip() if g1 else ''
    tset = T['a_tnone'] if (not g1 or re.sub(r'<br>.*', '', g1[6], flags=re.S).strip() in (unset, '—')) else T['a_tset'].format(t=g1[6])
    if RL and RL['kind'] == 'ref': tset += f" · {X0}{re.sub(r'<br>.*', '', crit, flags=re.S)}{X1_}"
    elif RL and RL['ratio'] is not None: tset += f" · {X0}{_frac(RL['ratio'], L7)}{X1_}"
    score = (re.search(r"<b>([\d.]+)</b><span class=of>/ 100</span>", t) or [None, ''])[1]
    mth = (re.search(r"</tbody></table><p class=s>([^<]*)</p>", t) or [None, ''])[1]
    al = re.search(r"</tbody></table><p class=s>[^<]*</p><p class=s>([^<]*)</p>", t)
    smp = next((x for x in moved if x.startswith('<div>') and '×' in x), '')
    reprow = re.search(r"<section class=repro[^>]*><h3>[^<]*</h3><table>(.*?)</table>", t, re.S)
    mt = re.search(r"<table class=mt[^>]*>.*?</table>", t, re.S)
    defs = []
    if mt:
        for row in re.findall(r"<tr>(.*?)</tr>", mt.group(0), re.S):
            tds = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            if len(tds) >= 3: defs.append((_txt(tds[0]), tds[-1]))
    from .report import NAMES                                                                                             
    W8 = r.get('weights_used') or {}
    wl = [f"{defs[i][0] if i < len(defs) else sk} {W8[sk]:g}" for i, (key, sk, _n, _d) in enumerate(NAMES) if sk in W8 and r['metrics'].get(key) is not None]
    score_b = L10['score1'] if wl and score else ''                                                    
    sc_rows = [(defs[i][0] if i < len(defs) else sk, float(r['metrics'][key]['score']), float(W8[sk])) for i, (key, sk, _n, _d) in enumerate(NAMES)
               if sk in W8 and r['metrics'].get(key) is not None and r['metrics'][key].get('score') is not None]
    sc_tab = ''
    if sc_rows and score:
        sw = sum(w for _, _, w in sc_rows); ss = sum(v * w for _, v, w in sc_rows); fv = float(r.get('fidelity') or 0)
        same10 = f'{ss / sw:.2f}' == f'{fv:.2f}'
        sc_tab = (f"<h3>{X0}{L10['a_sc']}{X1_}</h3><table class='akv asc'><tr>{''.join(f'<th>{x}</th>' for x in L10['sch'])}</tr>{X0}"
                  + ''.join(f"<tr><td>{e(n)}{' ' + L10['v1'] if k == 'shape_visual' else ''}</td><td class=num>{v:.3f}</td><td class=num>{w:g}</td><td class=num>{v * w:.2f}</td></tr>"
                            for (n, v, w), k in zip(sc_rows, [sk for key, sk, _n, _d in NAMES if sk in W8 and r['metrics'].get(key) is not None and r['metrics'][key].get('score') is not None]))
                  + f"{X1_}</table><p class=s>{X0}{e(L10['sct'].format(w=f'{sw:g}', s=f'{ss:.2f}', v=f'{ss / sw:.2f}'))} {L10['scsame'] if same10 else L10['scdiff'].format(f=f'{fv:.2f}')}{X1_}</p>")
    dfp = (f"<span class=a-draft>{no_txt}</span>" if (is_draft or sample_id) else f"{T['a_no']} <b>{no_txt}</b>")
    work = (re.search(r"<div class='om-work'>(?:<[^>]+>)*?([^<]+)</div>", t) or [None, ''])[1]
    tool = sep.join(x for x in (e(work) if work else '', e(T['setting'].format(p=f'{setting:g}')).rstrip(' →') if setting is not None else '') if x) or T['a_tool_none']
    N = 4
    def page(n, body):
        return (f"<div class=apage><div class=ahead><span>PM OmniMetric — {e(T['aud'])}</span><span>{dfp}</span></div>{body}"
                f"<div class=afoot><span>{no_txt}</span><span>{X0}{n} / {N}{X1_}</span></div></div>")
    so = list(enumerate(T['a_signs'])); so = so[::-1] if T.get('a_seal_rev', True) else so
    seal = (f"<table class=aseal><tr>{''.join(f'<th data-om-sign={i}>{x}</th>' for i, x in so)}</tr><tr>{'<td></td>' * 3}</tr></table>" if T['a_seal'] else '')
    calc10 = L10['calc'].format(m=_mmf(RL['lim']), L=Lf(RL['L']), p=format(RL['p'], 'g')) + ' · ' if RL and RL['kind'] == 'ref' and RL.get('lim') is not None else ''                       
    snw = ' · '.join(f'<span class=nw>{x}</span>' for x in L7['sample_note'].split(' · '))                                     
    dfp1 = dfp + (f"<br><span class=s>{X0}{snw}{X1_}</span>" if sample_id else '')
    p1 = (f"<div class=ah2><h2>{title}</h2>{seal}</div><table class=ameta><tr><th>{T['a_no']}</th><td>{dfp1}</td><th>{T['a_date']}</th><td>{X0}{_date(date, lg)}{X1_}</td></tr>"
          f"<tr><th>{T['a_eng']}</th><td>{eng}</td><th>{T['a_preset']}</th><td>{sub}</td></tr></table>"
          f"<h3>{T['a_tbl']}</h3><table class=atab><colgroup>" + ''.join(f'<col class=c{i}>' for i in range(1, 8)) + f"</colgroup><thead><tr>{head.group(1) if head else ''}</tr></thead><tbody>{atr}</tbody></table><p class=s>{X0}{T['a_note']}{X1_} · {T['a_sym']}</p>"
          f"<h3>{T['a_over']}</h3><p class=averdict><b>{X0}{ja_sym(vk)}{X1_} {vword}</b> — {vreason}</p>" + (f"<p class=abasis>{X0}{e(basis)}{X1_}</p>" if basis else '') +
          f"<p class=alimit><b>{X0}{limit}{X1_}</b></p><p>{T['a_fact'].format(v=g1v, t=tset)}" + (f"<br><span class=s>{X0}{calc10}{L8['src']}{X1_}</span>" if RL and RL['kind'] == 'ref' else '') + f"</p><p class=s>{pur}</p>"
          f"<h3>{T['a_rule']}</h3><p class=s>{rule_txt}</p><p class='s ascore'>{T['a_score'].format(s=score)}" + (f" · {X0}{e(score_b)}{X1_}" if score_b else '') + "</p>")
    cond = [(T['a_preset'], sub), (T['a_tool'], tool + (f"<br><span class=s>{X0}{e(set_tip)}{X1_}</span>" if setting is not None else '')), (T['a_samples'], _txt(smp)), (T['a_method'], mth), (T['a_align'], al.group(1) if al else T['a_noalign'])]
    p2 = (f"<h3>{T['a_cond']}</h3><table class=akv>{''.join(f'<tr><th>{a}</th><td>{b}</td></tr>' for a, b in cond)}</table>"
          f"<h3>{T['a_rep']}</h3><table class=akv>{reprow.group(1).replace('<td>', '<td>', 1) if reprow else ''}</table>"
          f"<p class=s>{T['meas']}: {sep.join(got)}<br>{T['nomeas']}: {sep.join(no)}</p>")
    v1l = L10['v1']
    vdef = [NAMES[i][1] for i in range(len(defs))] if len(defs) <= len(NAMES) else []
    p3 = (f"<h3>{T['a_def']}</h3><table class=akv>{''.join(f'<tr><th>{e(a)}' + (f' {X0}{v1l}{X1_}' if vdef and vdef[i] == 'shape_visual' else '') + f'</th><td>{b}</td></tr>' for i, (a, b) in enumerate(defs))}</table>"
          + f"<p class=s>{X0}{e(L10['i1def'])}{X1_}</p>"
          + (f"<h3>{X0}{L7['a_app']}{X1_}</h3><p>{app_txt}</p><p class=s>{app_how}</p>" if app_txt else '') + sc_tab)
    sign = ''.join(f"<td><b data-om-sign={i}>{s}</b>" + ''.join(f"<div class=asl><span>{x}</span></div>" for x in T['a_sign_rows']) + "</td>" for i, s in enumerate(T['a_signs']))
    p4 = f"<h3>{T['a_sign']}</h3><table class=asign><tr>{sign}</tr></table>"
    audit = (f"<section class=audit data-v=a><div class=om-ctl><button type=button class=om-btn data-om-print>{T['a_print']}</button>" + (f" <label class=om-signs>{e(L8['seal_l'])} <select data-om-signs>" + ''.join(f"<option>{e(o)}</option>" for o in T['a_seal_opt']) + "</select></label>" if T.get('a_seal_opt') else '') + f"</div>"
             + page(1, p1) + page(2, p2) + page(3, p3) + page(4, p4) + "</section>")

    t = re.sub(r"(<section class=p1b>.*?</tbody></table>)<p class=s>", r"\1<p class=s data-v=e>", t, count=1, flags=re.S)                                        
    for cls, v in (("<section class='p1 hero'>", 's'), ('<section class=reasons>', 's e'), ('<section class=p1b>', 's e'), ('<section class=cross>', 'e'),
                   ('<section class=p1c>', 's e'), ('<section class=metrics', 'e'), ('<section class=heat>', 'e'), ('<section class=repro', 'e')):
        t = t.replace(cls, cls.replace('<section', f'<section data-v="{v}"', 1), 1)
    t = re.sub(r"<section>(<h3>[^<]*</h3><div class=views)", r'<section data-v="s e" class=same>\1', t, count=1)
    if not (r.get('tolerance') or {}).get('tol_mm'):                                                      
        nx = f"<section data-v=s class=om-next><p>{X0}<b>{e(L10['next_h'])}</b> {e(L10['next'])}{X1_}</p></section>"
        t2 = re.sub(r'(<section data-v="s e" class=same>.*?</section>)', lambda m: m.group(1) + nx, t, count=1, flags=re.S)
        t = t2 if t2 != t else t.replace("<div id=page1-end class=pgbrk></div>", nx + "<div id=page1-end class=pgbrk></div>", 1)
    t = t.replace("<div id=page1-end class=pgbrk></div>", "<div id=page1-end class=pgbrk></div>" + eng_head + parts_sec + fix_sec, 1)
    t = t.replace("<div class='om-foot'>", audit + "<div class='om-foot'>", 1)
    nav = (f"<nav class=om-views aria-label=\"{T['tabs_l']}\">" + ''.join(f"<a href=\"?view={v}\" data-view={v}>{x}</a>" for v, x in zip(V, T['tabs'])) + "</nav>")
    t = t.replace("<main>", nav + "<main>", 1)

    tol9 = None
    if um:
        _ev = r.get('evidence') or {}; _c = r.get('certified') or {}; _cl = r.get('clearance') or {}; k9 = 1000 * um
        _g = [x for x in (_cl.get('max_closer_mm'), _cl.get('max_wider_mm')) if x is not None]
        tol9 = dict(mx=k9 * mx['value'], ub=_c.get('ub_mm'), gap=max(_g) if _g else None,
                    q=[[k9 * x for x in (_ev.get('orig_to_result') or [])], [k9 * x for x in (_ev.get('result_to_orig') or [])]], s=T['mytol_all'])
    data = json.dumps(dict(parts=[{k: p[k] for k in ('id', 'name', 'mm', 'pct', 'n', 'st')} for p in P], lang=lg, tol=tol9), ensure_ascii=False).replace('</', '<\\/')
    t = t.replace('</style>', '\n' + _read('om-views.css') + '\n</style>', 1)
    t = t.replace('</main><script>', f"</main><script type=application/json id=om-data>{data}</script><script>", 1)
    t = t.replace('</script></html>', '\n' + _read('om-views.js') + '\n</script></html>', 1)
    return t


def _read(name):
    import os
    return open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'design_v2', name), encoding='utf-8').read()
