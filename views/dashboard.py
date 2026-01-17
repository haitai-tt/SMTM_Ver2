import streamlit as st
import pandas as pd
import numpy as np
import altair as alt
from datetime import datetime, timedelta
import utils

def render_dashboard():
    st.header("🚀 투자 현황 대시보드 (Dashboard)")

    # --------------------------------------------------------------------------------
    # 1. 데이터 로드 및 전처리
    # --------------------------------------------------------------------------------
    
    # (1) 목표 데이터 로드
    goal_df = utils.load_data("goals")
    if goal_df.empty:
        st.warning("⚠️ 목표 설정이 되어있지 않습니다. '목표 설정' 탭에서 먼저 목표를 수립해주세요.")
        return
    
    goal_config = goal_df.iloc[-1] # 가장 최근 설정값
    target_return_rate = float(goal_config['expected_return']) # 목표 수익률 (%)
    target_amt_final = int(goal_config['target_amount'])       # 최종 목표액
    annual_inv = int(goal_config['annual_invest'])             # 연간 추가 납입액
    
    # (2) 포트폴리오(실적) 데이터 로드
    tx_df = utils.load_data("transactions")
    if tx_df.empty:
        st.info("거래 내역이 없어 분석할 수 없습니다.")
        return

    # (3) 현금 데이터 로드
    try:
        cash_df = utils.load_data("cash_balance")
        current_cash = int(cash_df.iloc[-1]['amount']) if not cash_df.empty else 0
    except:
        current_cash = 0

    # --------------------------------------------------------------------------------
    # 2. 핵심 지표 계산 (Logic)
    # --------------------------------------------------------------------------------
    
    # A. 투자 시작일 및 경과 기간 계산
    start_date = pd.to_datetime(tx_df['date']).min()
    today = datetime.now()
    days_elapsed = (today - start_date).days
    #print(days_elapsed)
    years_elapsed = days_elapsed / 365.0
    
    # B. 현재 총 자산 (주식 평가액 + 현금)
    # utils 함수를 활용해 현재 시점의 평가액 가져오기 (CAGR 계산용 데이터 활용)
    perf_df = utils.calculate_strategy_daily_performance(tx_df, "평가금액(Valuation)")
    
    if perf_df.empty:
        current_stock_val = 0
    else:
        # 가장 최근 날짜의 모든 전략 평가액 합계
        latest_date = perf_df['date'].max()
        current_stock_val = perf_df[perf_df['date'] == latest_date]['eval_amt'].sum()

    current_total_asset = current_stock_val + current_cash

    # C. 현재 시점의 목표 금액 (Expected Asset Value) 계산
    # FV = P(1+r)^n + c{ ((1+r)^n - 1) / r }
    # P: 초기 자산 (목표 설정 당시 자산이나, 여기서는 시뮬레이션 편의상 최초 투자금으로 가정 혹은 역산)
    # 정확한 비교를 위해: Dashboard는 '오늘' 기준으로 목표 궤적 상 어디에 있는지 봅니다.
    
    # 목표 궤적 생성을 위한 초기 자산 추정 (현재 자산에서 역산하거나, 설정값 사용)
    # 여기서는 goal_setting의 'current_assets'을 P0로 보고, 시작일로부터 흐름을 만듭니다.
    p0 = float(goal_config['current_assets']) 
    r = target_return_rate / 100.0
    
    # 현재 시점(years_elapsed)에서의 이론적 목표액
    if r == 0:
        target_asset_today = p0 + (annual_inv * years_elapsed)
    else:
        target_asset_today = p0 * ((1 + r) ** years_elapsed) + \
                             annual_inv * (((1 + r) ** years_elapsed - 1) / r)

    # D. 현재 포트폴리오 CAGR 계산
    # 전체 기간 누적 수익률 기반 CAGR

    initial_invested = tx_df['price'] * tx_df['quantity'] # 매수/매도 반영된 투자원금? 
    # 정확히는: 총 투입 원금(Net Investment) 대비 현재 가치
    # 편의상 utils 로직을 참고하여 전체 Net Invest Sum 가져옴
    total_invested_principal = tx_df.apply(lambda x: x['price'] * x['quantity'] if x['type']=='BUY' else -x['price']*x['quantity'], axis=1).sum()
    
    # print(current_total_asset)
    # print(total_invested_principal)
    # print(years_elapsed)

    # 누적 투자금이 0 이라거나 너무 작으면 CAGR 왜곡되므로 예외처리
    if total_invested_principal > 0 and years_elapsed > 0.1:
        current_cagr = ((current_stock_val / (total_invested_principal)) ** (1 / years_elapsed) - 1) * 100
    else:
        current_cagr = 0.0

    current_cagr_include_money = ((current_total_asset / (total_invested_principal+current_cash)) ** (1 / years_elapsed) - 1) * 100
    
    # --------------------------------------------------------------------------------
    # 3. UI 렌더링: KPI Metrics
    # --------------------------------------------------------------------------------
    
    st.markdown("### 🎯 목표 달성 현황")
    
    m1, m2, m3, m4 = st.columns(4)
    
    # (1) 자산 달성률 (목표 대비)
    asset_diff = current_total_asset - target_asset_today
    achievement_rate = (current_total_asset / target_asset_today * 100) if target_asset_today > 0 else 0
    
    m1.metric(
        "현재 총 자산", 
        f"{int(current_total_asset):,} 원",
        f"{int(asset_diff):,} 원 ({achievement_rate:.1f}%)",
        help="목표 궤적상의 오늘 날짜 예정 금액 대비 차이입니다."
    )

    # (2) 수익률 성과 (CAGR)
    cagr_diff = current_cagr - target_return_rate
    m2.metric(
        "현재 수익률 (CAGR)",
        f"{current_cagr:.2f} %",
        f"{cagr_diff:.2f} %p",
        help="목표 수익률 대비 초과/미달 성과입니다."
    )
    
    cagr_money_diff = current_cagr_include_money - target_return_rate
    # (3) 올해 목표 달성 (올해 말 기준 예상치 vs 현재) - 단순화하여 연간 목표치 표시
    m3.metric(
        "현금 포함 현재 수익률 (CAGR)",
        f"{current_cagr_include_money:.2f} %",
        f"{cagr_money_diff:.2f} %p",
        help="목표 수익률 대비 초과/미달 성과입니다."
    )
    
    # (4) 예상 도달 시기 (Projections)
    # 현재 CAGR 유지 시 30억(target_amt_final) 도달까지 남은 시간
    if current_cagr > 0 and current_total_asset > 0:
        # FV = PV * (1+r)^n -> n = ln(FV/PV) / ln(1+r) (추가 불입 제외 단순 계산)
        import math
        try:
            years_to_go = math.log(target_amt_final / current_total_asset) / math.log(1 + current_cagr/100)
            finish_year = today.year + int(years_to_go)
            m4.metric("목표 달성 예상 연도", f"{finish_year}년", f"앞으로 {int(years_to_go)}년")
        except:
            m4.metric("목표 달성 예상", "계산 불가", "수익률 저조")
    else:
        m4.metric("목표 달성 예상", "데이터 부족", "수익률/자산 확인")

    st.divider()

    # --------------------------------------------------------------------------------
    # 4. 시계열 그래프 생성 (Target Curve vs Actual Curve)
    # --------------------------------------------------------------------------------
    
    st.subheader("📈 자산 성장 & 수익률 비교")
    
    # 기간 선택 (5년 / 전체)
    period_opt = st.radio("조회 기간", ["전체(All)", "최근 5년"], horizontal=True)
    
    # 날짜 필터링
    if period_opt == "최근 5년":
        filter_start_date = today - timedelta(days=365*5)
        if filter_start_date < start_date: filter_start_date = start_date
    else:
        filter_start_date = start_date

    # --- [데이터 생성 로직] ---
    
    # 1. Actual Series (Daily Total Asset)
    # perf_df는 전략별 데이터이므로 날짜별 합계 필요
    daily_actual = perf_df.groupby('date')['eval_amt'].sum().reset_index()
    # 현금은 과거 데이터를 정확히 알 수 없으므로, 현재 현금을 Base로 깔아주거나(오차 존재),
    # 시각적 편의를 위해 '주식 평가액' + '현재 현금'을 일괄 적용 (약식)
    # *정석: 일별 현금 잔고 History 테이블이 있어야 함. 여기선 약식 적용*
    daily_actual['total_asset'] = daily_actual['eval_amt'] + current_cash
    daily_actual['type'] = '실제 자산 (Actual)'
    
    # 2. Target Series (Daily Goal Trajectory)
    # filter_start_date 부터 today 까지 일별 목표 금액 생성
    date_idx = pd.date_range(start=filter_start_date, end=today, freq='D')
    target_series = []
    
    for d in date_idx:
        dt_years = (d - start_date).days / 365.0
        if dt_years < 0: dt_years = 0
        
        # 복리 계산
        if r == 0:
            val = p0 + (annual_inv * dt_years)
        else:
            val = p0 * ((1 + r) ** dt_years) + annual_inv * (((1 + r) ** dt_years - 1) / r)
            
        target_series.append({'date': d, 'total_asset': val, 'type': '목표 자산 (Target)'})
    
    daily_target = pd.DataFrame(target_series)
    
    # 병합
    chart_df = pd.concat([
        daily_actual[daily_actual['date'] >= filter_start_date][['date', 'total_asset', 'type']],
        daily_target[['date', 'total_asset', 'type']]
    ])

    # --- [Chart 1: 자산 성장 비교] ---
    asset_chart = alt.Chart(chart_df).mark_line().encode(
        x=alt.X('date:T', title='기간'),
        y=alt.Y('total_asset:Q', title='자산 평가액 (원)'),
        color=alt.Color('type:N', title='구분', scale=alt.Scale(domain=['실제 자산 (Actual)', '목표 자산 (Target)'], range=['#2980b9', '#95a5a6'])),
        strokeDash=alt.condition(
            alt.datum.type == '목표 자산 (Target)',
            alt.value([5, 5]),  # 점선
            alt.value([0])      # 실선
        ),
        tooltip=[alt.Tooltip('date', title='날짜', format='%Y-%m-%d'), alt.Tooltip('total_asset', title='금액', format=',')]
    ).properties(height=350, title="목표 대비 자산 성장 추이")
    
    st.altair_chart(asset_chart, use_container_width=True)

# --- [Chart 2: 수익률(CAGR) 비교 (정밀 계산 버전)] ---
    
    # 1. 실제 투자 원금(Principal) 일별 흐름 계산
    # tx_df를 활용해 날짜별 순수 유입금액(Net Flow)을 계산합니다.
    # BUY: 원금 투입(+), SELL: 원금 회수(-)로 간주 (단순 현금흐름 기준)
    tx_df_sorted = tx_df.copy()
    tx_df_sorted['date'] = pd.to_datetime(tx_df_sorted['date'])
    tx_df_sorted['net_flow'] = tx_df_sorted.apply(
        lambda x: x['price'] * x['quantity'] if x['type'] == 'BUY' else -x['price'] * x['quantity'], 
        axis=1
    )
    
    # 날짜별 투자금 합계
    daily_invest_flow = tx_df_sorted.groupby('date')['net_flow'].sum().reset_index()
    
    
    daily_actual = pd.merge(daily_actual, daily_invest_flow, on='date', how='left')
    # 2. daily_actual 데이터프레임에 투자금 데이터 병합
    daily_actual['net_flow'] = daily_actual['net_flow'].fillna(0)
    #print(daily_actual)
    # 3. 누적 투자 원금 (Cumulative Principal) 계산
    # 주식 누적 투입금 + 현재 보유 현금 (현금은 히스토리가 없으므로 상수로 처리하여 분모에 반영)
    #print(daily_actual)
    daily_actual['cum_stock_principal'] = daily_actual['net_flow'].cumsum()
    daily_actual['real_principal'] = daily_actual['cum_stock_principal'] + current_cash
    
    # 경과 일수 계산
    daily_actual['days'] = (daily_actual['date'] - start_date).dt.days
    
    # 4. 정밀 CAGR 계산 함수
    def calc_rolling_cagr(row):
        # 투자 초기(30일 미만)이거나 원금이 0 이하인 경우 계산 제외
        if row['days'] < 30 or row['real_principal'] <= 0:
            return 0
        
        # 공식: (현재자산 / 투자원금) ^ (1 / 연환산기간) - 1
        years = row['days'] / 365.0
        
        # 자산이 원금보다 적을 경우(손실)에도 계산 가능하도록 처리
        try:
            val = ((row['total_asset'] / row['real_principal']) ** (1 / years) - 1) * 100
        except:
            val = 0
            
        return val

    # CAGR 컬럼 생성
    daily_actual['cagr'] = daily_actual.apply(calc_rolling_cagr, axis=1)
    daily_actual['cagr_type'] = '현재 수익률 (CAGR)'
    
    # 목표 수익률 (상수선)
    daily_target['cagr'] = target_return_rate
    daily_target['cagr_type'] = '목표 수익률 (Target)'
    
    cagr_chart_df = pd.concat([
        daily_actual[daily_actual['date'] >= filter_start_date][['date', 'cagr', 'cagr_type']],
        daily_target[['date', 'cagr', 'cagr_type']]
    ])
    
    # 튀는 값 제거 (CAGR 시각화 안정화)
    cagr_chart_df = cagr_chart_df[cagr_chart_df['cagr'].between(-50, 100)] 

    cagr_chart = alt.Chart(cagr_chart_df).mark_line().encode(
        x=alt.X('date:T', title='기간'),
        y=alt.Y('cagr:Q', title='연평균 수익률 (%)'),
        color=alt.Color('cagr_type:N', title='구분', scale=alt.Scale(domain=['현재 수익률 (CAGR)', '목표 수익률 (Target)'], range=['#e74c3c', '#95a5a6'])),
        strokeDash=alt.condition(
            alt.datum.cagr_type == '목표 수익률 (Target)',
            alt.value([5, 5]),
            alt.value([0])
        ),
        tooltip=[alt.Tooltip('date', format='%Y-%m-%d'), alt.Tooltip('cagr', format='.2f')]
    ).properties(height=300, title="목표 대비 수익률(CAGR) 추이")

    st.altair_chart(cagr_chart, use_container_width=True)
    
    # 5. 전문가 코멘트 (간단한 규칙 기반)
    st.info(f"💡 **Insight:** 현재 자산 달성률은 **{achievement_rate:.1f}%** 입니다. " + 
            ("목표를 초과 달성 중입니다! 훌륭합니다." if achievement_rate >= 100 else "목표 궤적보다 조금 뒤처져 있습니다. 추가 납입이나 포트폴리오 조정을 고려해보세요."))