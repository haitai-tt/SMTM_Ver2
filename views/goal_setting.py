import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import utils

def render_goals():
    st.header("🎯 재무 목표 설정 및 시뮬레이션")
    
    df = utils.load_data("goals")
    current_data = df.iloc[0]
    
    with st.form("goal_form"):
        col1, col2, col3 = st.columns(3)
        
        with col1:
            # [변경] 콤마 표기를 위해 text_input 사용 후 쉼표 제거하여 정수 변환
            target_str = st.text_input(
                "은퇴 목표 금액 (현재가치, 원)", 
                value=f"{int(current_data['target_amount']):,}"
            )
            target_amt = int(target_str.replace(',', ''))

            asset_str = st.text_input(
                "현재 보유 자산 (원)", 
                value=f"{int(current_data['current_assets']):,}"
            )
            cur_asset = int(asset_str.replace(',', ''))

        with col2:
            # 기간은 콤마 불필요하므로 number_input 유지
            years = st.number_input(
                "은퇴까지 남은 기간 (년)", 
                value=int(current_data['years_left'])
            )
            
            # [변경] 연간 투자액 콤마 적용
            inv_str = st.text_input(
                "연간 추가 투자액 (원)", 
                value=f"{int(current_data['annual_invest']):,}"
            )
            annual_inv = int(inv_str.replace(',', ''))

        with col3:
            # 수익률은 소수점이 필요하므로 number_input 유지 (format 적용)
            exp_return = st.number_input(
                "연간 목표 수익률 (%)", 
                value=float(current_data['expected_return']), 
                format="%.2f"
            )
            inflation = st.number_input(
                "예상 물가 상승률 (%)", 
                value=float(current_data['inflation_rate']), 
                format="%.2f"
            )
            
        submitted = st.form_submit_button("설정 저장 및 시뮬레이션")
        
        if submitted:
            new_data = {
                "target_amount": target_amt, "years_left": years, 
                "expected_return": exp_return, "annual_invest": annual_inv,
                "current_assets": cur_asset, "inflation_rate": inflation
            }
            utils.save_data("goals", pd.DataFrame([new_data]))
            st.success("목표가 업데이트되었습니다!")
            st.session_state['goals_updated'] = True

    # Simulation Logic using Utils
    nominal_future_asset = utils.calculate_compound_interest(cur_asset, annual_inv, years, exp_return)
    real_future_value = nominal_future_asset / ((1 + inflation/100) ** years)
    
    st.divider()
    st.subheader("🔮 미래 자산 시뮬레이션 결과")
    
    m_col1, m_col2, m_col3 = st.columns(3)
    m_col1.metric("25년 후 자산 (명목가치)", f"{nominal_future_asset/100000000:.2f}억 원")
    m_col2.metric("25년 후 자산 (현재가치)", f"{real_future_value/100000000:.2f}억 원", help="물가상승률 반영")
    
    monthly_withdrawal = real_future_value / (30 * 12)
    m_col3.metric("은퇴 후 월 사용가능액 (현재가치)", f"{monthly_withdrawal/10000:.0f}만 원")

    # Chart
    years_arr = np.arange(0, years + 1)
    vals = [utils.calculate_compound_interest(cur_asset, annual_inv, y, exp_return) for y in years_arr]
    
    fig = px.line(x=years_arr, y=vals, labels={'x': '경과 년수', 'y': '자산 규모(원)'}, title="자산 성장 곡선")
    st.plotly_chart(fig, use_container_width=True)