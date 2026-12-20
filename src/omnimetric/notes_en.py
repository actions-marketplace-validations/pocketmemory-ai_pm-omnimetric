# -*- coding: utf-8 -*-
"""English view of Korean explanatory strings in the OmniMetric result JSON (notes, method, note, read_as ...).

Use:  from notes_en import view_en;  en = view_en(result_dict)   # new object, original untouched
Strings that match nothing are returned unchanged. Keys verdict / level / msg are skipped (handled elsewhere).
Source places: core.py notes.append(...), load.py / fbx_sdk.py notes, indep.py / structure.py / render.py method.
"""
import re

# (korean template with {} for each f-string placeholder, english with \1 \2 ...). Specific before generic.
_T = [
    # --- core.py: unit / alignment / scale
    ('결과 형식 {}는 {}을(를) 담을 수 없어 정보·구조 점수와 판정에서 뺐습니다(형식 한계).', r'The result format \1 cannot hold \2, so these were left out of the information/structure score and the verdict (format limit).'),
    ('결과 형식 {}는 색·텍스처를 담을 수 없어 텍스처 점수와 판정에서 뺐습니다(형식 한계, 가중치 재분배).', r'The result format \1 cannot hold color or texture, so the texture score was left out of the score and the verdict (format limit, weights redistributed).'),
    ('단위: 사용자가 정한 대로 1단위 = {}', r'Unit: 1 unit = \1, as set by the user'),
    ('단위 맞춤: 결과 {} m/단위 → 원본 {} m/단위(×{})', r'Unit matched: result \1 m/unit -> original \2 m/unit (x\3)'),
    ('자동 맞춤 적용: 축 {}, 단위 ×{}, 위치 이동 {}(원본 단위)', r'Auto-alignment applied: axis \1, unit x\2, position shift \3 (original units)'),
    ('자동 맞춤 요청 — 축·단위가 같고 위치 차이({}, 대각선의 {}%)가 1% 미만이라 옮기지 않고 형상 차이로 그대로 잼',
     r'Auto-alignment requested - axis and unit match and the position offset (\1, \2% of the diagonal) is under 1%, so it was not moved and is counted as shape difference'),
    ('좌표가 원점에서 멂(중심 {}) → 계산 정밀도를 위해 두 파일을 같은 양만큼 옮긴 뒤 측정(결과에는 영향 없음)',
     r'Coordinates are far from the origin (center \1) - both files were shifted by the same amount for numeric precision before measuring (no effect on the result)'),
    ('결과가 모든 방향으로 {}% 커서 크기를 맞춘 뒤 형상을 측정함(맞추면 평균 거리 {} → {})',
     r'Result is \1% larger in every direction; shape was measured after matching size (mean distance \2 -> \3 after matching)'),
    ('결과가 모든 방향으로 {}% 큼 — 고객 허용 오차 판정이라 크기를 맞추지 않고 그대로 잼',
     r'Result is \1% larger in every direction - because this is a customer-tolerance judgement, size was not matched and it was measured as is'),
    ('결과 상자가 모든 방향으로 {}% 크지만 배율로 설명되지 않음(크기를 맞춰도 평균 거리 {} → {}) — 표면이 고르게 밀린 것으로 보고 크기 보정 없이 그대로 잼',
     r'Result bounding box is \1% larger in every direction but a scale does not explain it (mean distance \2 -> \3 even after matching) - treated as an evenly offset surface and measured without size correction'),
    ('최대 오차: 표면 전체를 빠짐없이 재서 {}(표본만으로는 {})', r'Max error: measured over the whole surface without gaps, \1 (\2 from samples alone)'),
    ('표본 최대({})가 계산 상한({})보다 커서 상한까지로 맞춤(표본 float32 근사 오차)',
     r'Sample max (\1) exceeded the computed upper bound (\2), so it was clamped to the bound (float32 approximation error in samples)'),
    # --- core.py: orientation / normals / holes
    ('허용 오차 {}mm 판정 불가 — 파일에 단위 정보가 없음(OBJ·STL·PLY)',
     r'Tolerance \1 mm cannot be judged - the file has no unit information (OBJ/STL/PLY)'),
    # --- core.py: flags dropped
    ('{} 표시는 결과에 새로 뚫린 구멍(원본 표면 {}%) 때문이라 뺌', r'Flags \1 removed because of new holes in the result (\2% of the original surface)'),
    ('{} 표시는 부품 통째 빠짐({}) 때문이라 뺌 — 사라진 부품으로 함께 셈', r'Flags \1 removed because whole parts are missing (\2) - counted as missing parts'),
    ('작은 부품 빠짐 {}개({}) — 이름이 결과에 없고, 그 부품 표면 점 90% 이상의 자리에 결과엔 이웃 면만 남음(두 방법 일치)',
     r'Small parts missing: \1 (\2) - the name is not in the result and at the place of at least 90% of the surface points of that part only the neighbouring surfaces are left (two methods agree)'),
    ('{} 표시는 {} 때문이라 뺌', r'Flags \1 removed because of \2'),
    # --- core.py: mass / parts
    ('질량 특성: 원본·결과가 닫힌 모양이 아니라(열린 모서리 {}·{}) 부피 비교는 판정에서 뺌',
     r'Mass properties: original/result are not closed shapes (open edges \1 / \2), so the volume comparison is excluded from the verdict'),
    ('저장 노드 수 {} → {}개(같은 부품을 조각 노드로 나눠 저장) — 원본 부품 기준으로는 {} → {}개',
     r'Stored node count \1 -> \2 (the same part is stored split into piece nodes) - by original parts: \3 -> \4'),
    # --- load.py / fbx_sdk.py
    ('{} → 촘촘한 메시(OpenCASCADE, 대각선의 0.005%) 변환 후 측정 — 원본 곡면 기준',
     r'\1 -> dense mesh (OpenCASCADE, 0.005% of the diagonal) converted, then measured - against the original curved surface'),
    ('FBX → {}(Blender) 변환 후 측정', r'FBX -> \1 (Blender) converted, then measured'),
    ('압축 GLB({}) → 압축을 푼 뒤 측정', r'Compressed GLB (\1) -> measured after decompression'),
    ('깨진 숫자(NaN 등) 정점 {}개 → 그 정점을 쓰는 면 {}개 제외', r'\1 vertices with broken numbers (NaN etc.) -> \2 faces using them excluded'),
    ('완전히 겹친 중복 면 {}개 제거', r'\1 exactly overlapping duplicate faces removed'),
    ('FBX(FBX SDK로 바로 읽음) 단위 1={}cm → 미터, 위쪽 축 {}', r'FBX (read directly with the FBX SDK) unit 1=\1 cm -> meters, up axis \2'),
    ('스킨·블렌드셰이프가 붙은 메시 {}개 — 바인드 자세(변형 전) 그대로 측정',
     r'\1 meshes with skin/blend shapes - measured in the bind pose (before deformation)'),
    ('USD upAxis={}, metersPerUnit={} (파일에 없음 — 기본값)', r'USD upAxis=\1, metersPerUnit=\2 (not in file - default)'),
    # --- core.py: read_as
    ('1단위 = 1{}(사용자 지정)', r'1 unit = 1\1 (user specified)'),
]
# "<what> failed: <exception name>" notes (core.py)
_FAIL = [
    ('독립 재측정', 'Independent re-measurement'), ('구멍 면적 점검', 'Hole area check'), ('자기 교차 검사', 'Self-intersection check'),
    ('법선(음영) 비교', 'Normal (shading) comparison'), ('사라진 부품 자리 설명', 'Missing-part location explanation'),
    ('부품 통째 빠짐 점검', 'Whole-part missing check'), ('작은 부품 빠짐 점검', 'Small missing part check'), ('질량 특성 계산', 'Mass properties calculation'),
    ('CAD 원본 값 비교', 'CAD source value comparison'), ('UV·재질 비교', 'UV/material comparison'),
    ('충돌 형상 겹침률 계산', 'Collision shape overlap calculation'), 
    ('허용 오차 판정', 'Tolerance judgement'), ('정보·구조 비교', 'Info/structure comparison'), ('안 보이는 면 비교', 'Hidden-face comparison'),
    ('색 비교 그림 건너뜀 — 이 PC에서 OpenGL 그리기를 못 함(판정·점수 그대로)', 'Color comparison images skipped - OpenGL drawing is not available on this machine (verdict and scores unchanged)'),
    ('형상 렌더', 'Shape render'), ('텍스처 렌더(보고서 그림용)', 'Texture render (for report figures)'), ('물리 값 대조', 'Physical value comparison'),
]
for _k, _e in _FAIL:
    _T.append((_k + ' 실패: {}', _e + r' failed: \1'))

FIXED_EN = {
    '크기·위치가 크게 달라 최대 오차 정밀 재계산은 생략(판정은 이미 불합격)': 'Size and position differ greatly, so the precise max-error recalculation was skipped (verdict is already fail)',
    '크기·위치가 크게 달라 독립 재측정은 생략(판정은 이미 불합격)': 'Size and position differ greatly, so the independent re-measurement was skipped (verdict is already fail)',
    '날카로운 모서리 없음 → 모서리 보존은 계산 제외': 'No sharp edges -> edge preservation excluded from the calculation',
    '원본 꼭짓점 법선이 면마다 각진 법선(면 방향과 같음) → 결과에 없어도 뷰어가 같은 음영으로 그림':
        'The original vertex normals are flat (same as face directions), so viewers draw the same shading even though the result has none',
    '원본엔 꼭짓점 법선이 있는데 결과엔 없음 — 뷰어가 다시 계산(각진·매끈 음영이 원본과 다를 수 있음)':
        'The original has vertex normals but the result does not - the viewer recomputes them (faceted/smooth shading may differ from the original)',
    '원본에 색·텍스처가 없음 → 텍스처 점수 해당 없음(가중치 재분배)': 'The original has no color/texture -> texture score not applicable (weights redistributed)',
    'CAD 변환 재사용(같은 파일 지문)': 'CAD conversion reused (same file fingerprint)',
    'IFC → 메시(IfcOpenShell, 요소마다 이름 유지) 변환 후 측정': 'IFC -> mesh (IfcOpenShell, element names kept) converted, then measured',
    'FBX → GLB(FBX2glTF) 변환 후 측정': 'FBX -> GLB (FBX2glTF) converted, then measured',
    '정규화 양자화 GLB → 좌표를 풀어(dequantize) 측정': 'Normalized quantized GLB -> measured after dequantizing coordinates',
    '양자화 GLB(KHR_mesh_quantization) — 좌표 복원 후 측정': 'Quantized GLB (KHR_mesh_quantization) - measured after restoring coordinates',
    '1단위 = 1m(glTF 표준)': '1 unit = 1 m (glTF standard)',
    '표면 색 직접 대조(Lab ΔE, 렌더러 영향 없음)': 'Direct surface color comparison (Lab \u0394E, independent of the renderer)',
    '100% 칸 = 지표 최대와 같은 정밀 값': '100% cell = same precise value as the metric max',
    '참고(열림) — 열린 부품은 질량·관성 합계에서 뺌': 'Reference (open) - open parts are excluded from mass/inertia totals',
    'Studio Performance %와 같은 식(감축률 평균) — 렌더링 성능을 잰 값이 아님': 'Same formula as Studio Performance % (mean reduction rate) - not a measure of rendering performance',
    '독립 재측정(덮개 점 KD + 평면·모서리 거리, float64)': 'Independent re-measurement (cover-point KD + plane/edge distance, float64)',
    '가중 평균(이름·계층 3, 속성 2, UV·재질·인스턴스 1, 원본 10개 미만이면 개수 비율만큼 가볍게)':
        'Weighted average (name/hierarchy 3, attributes 2, UV/material/instance 1; lighter in proportion to count if the original has fewer than 10)',
    'CPU 광선(평행 투영 14방향)': 'CPU ray casting (parallel projection, 14 directions)',
    '사라짐': 'missing', '붕괴': 'collapsed',
}

# words that can appear as captured values inside templates (core.AXES names)
_WORDS = {'Y위→Z위': 'Y-up -> Z-up', 'Z위→Y위': 'Z-up -> Y-up', '그대로': 'unchanged',
          '부품 이름': 'part names', '계층': 'hierarchy', '속성': 'attributes', '재질': 'materials', '인스턴스': 'instances'}

NOTES_EN = []
for _ko, _en in _T:
    NOTES_EN.append(('^' + '(.+?)'.join(re.escape(p) for p in _ko.split('{}')) + '$', _en))
_RX = [(re.compile(r, re.S), e) for r, e in NOTES_EN]
_PREFIX = (('원본: ', 'Original: '), ('결과: ', 'Result: '))
_HAN = re.compile('[\uac00-\ud7a3]')
_SKIP = ('verdict', 'level', 'msg')


def _core(s):
    if s in FIXED_EN:
        return FIXED_EN[s]
    for rx, e in _RX:
        if rx.match(s):
            out = rx.sub(e, s, count=1)
            for k, v in _WORDS.items():
                out = out.replace(k, v)
            return out
    return s


def to_en(s):
    if not isinstance(s, str) or not _HAN.search(s):
        return s
    for p, q in _PREFIX:
        if s.startswith(p):
            return q + _core(s[len(p):])
    return _core(s)


def view_en(v):
    if isinstance(v, dict):
        return {k: (x if k in _SKIP else view_en(x)) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [view_en(x) for x in v]
    if isinstance(v, str):
        return to_en(v)
    return v


if __name__ == '__main__':
    vals = ['9.505', '1.23', '0.042', '3']
    n = 0
    for (ko, _), (rx, _e) in zip(_T, _RX):
        k = 0
        s = ''
        for i, part in enumerate(ko.split('{}')):
            if i: s += vals[(i - 1) % 4]; 
            s += part
        for pre in ('', '원본: ', '결과: '):
            t = to_en(pre + s)
            assert t != pre + s and not _HAN.search(t), (pre + s, t)
        n += 1
    assert to_en('자동 맞춤 적용: 축 Z위→Y위, 단위 ×1, 위치 이동 0.5(원본 단위)').count('Z-up -> Y-up') == 1
    for ko in FIXED_EN:
        t = to_en(ko)
        assert t != ko and not _HAN.search(t), (ko, t)
    assert to_en('결과: IFC → 메시(IfcOpenShell, 요소마다 이름 유지) 변환 후 측정').startswith('Result: ')
    assert to_en('알 수 없는 문장') == '알 수 없는 문장'
    d = view_en({'verdict': '합격', 'notes': ['원본: 완전히 겹친 중복 면 3개 제거'], 'info': {'method': '사라짐'}, 'x': 1})
    assert d['verdict'] == '합격' and d['notes'][0] == 'Original: 3 exactly overlapping duplicate faces removed' and d['info']['method'] == 'missing'
    print(f'{n} templates, all pass ({len(FIXED_EN)} fixed)')
