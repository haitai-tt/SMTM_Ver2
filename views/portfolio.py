import streamlit as st
import pandas as pd
import plotly.express as px
import utils 
from datetime import datetime
import sqlite3
import altair as alt


def render_portfolio():
    st.header("💼 포트폴리오 관리 (Smart Portfolio)")
    
    # 데이터 로드
    tx_df = utils.load_data("transactions")
    
    # [NEW] 현금 데이터 로드 (파일이 없으면 0으로 초기화)
    try:
        cash_df = utils.load_data("cash_balance")
        if not cash_df.empty:
            current_cash = int(cash_df.iloc[-1]['amount'])
        else:
            current_cash = 0
    except:
        current_cash = 0

    col_input1, col_input2 = st.columns([2, 1])

    with col_input1:
        # --- [섹션 1: 거래 내역 입력] ---
        with st.expander("➕ 주식 거래 내역 추가 (Buy/Sell)", expanded=False):
            with st.form("tx_form"):
                c1, c2, c3, c4 = st.columns(4)
                input_date = c1.date_input("거래일자")
                strategy = c2.selectbox("전략 구분", ["1.Index Core", "2.All-Weather", "3.Alpha", "4.Dividend"])
                
                ticker_options = utils.get_ticker_selection_list()
                if not ticker_options:
                    selected_ticker_str = c3.text_input("종목코드 직접 입력", value="SPY")
                else:
                    selected_ticker_str = c3.selectbox("종목 선택", options=ticker_options)
                
                tx_type = c4.selectbox("거래유형", ["BUY", "SELL"])
                
                c5, c6 = st.columns(2)
                price = c5.number_input("단가 (0=자동조회)", min_value=0.0, value=0.0, step=0.1, format="%.2f")
                qty = c6.number_input("수량", min_value=1, value=1)
                
                submit_tx = st.form_submit_button("주식 거래 입력")
                
                if submit_tx:
                    # (기존 로직 유지)
                    if "|" in selected_ticker_str:
                        symbol = selected_ticker_str.split("|")[0].strip()
                        name = selected_ticker_str.split("|")[1].strip()
                    else:
                        symbol = selected_ticker_str.strip()
                        name = symbol 

                    final_price = price
                    note_msg = "" 

                    if final_price == 0.0:
                        with st.spinner(f"'{symbol}' 시세 조회 중..."):
                            fetched_price, found_date = utils.get_closest_price(symbol, input_date)
                        
                        if fetched_price is None:
                            st.error(f"❌ {symbol} 시세 데이터 없음.")
                            st.stop()
                        else:
                            final_price = fetched_price
                            if str(found_date) != str(input_date):
                                note_msg = f"ℹ️ {found_date} 종가({final_price:,.2f}) 적용됨."
                            else:
                                note_msg = f"✅ 자동 적용 완료."

                    new_tx = pd.DataFrame([{
                        "date": input_date, "strategy": strategy, "ticker": symbol, "name": name,
                        "type": tx_type, "price": float(final_price), "quantity": int(qty)
                    }])
                    
                    updated_df = pd.concat([tx_df, new_tx], ignore_index=True)
                    utils.save_data("transactions", updated_df)
                    if note_msg: st.success(note_msg)
                    else: st.success("저장 완료.")
                    st.rerun()

    with col_input2:
        # --- [NEW 섹션: 현금 자산 입력] ---
        with st.expander("💰 현금 자산 관리", expanded=False):
            with st.form("cash_form"):
                st.write("현재 보유 현금 잔고를 입력하세요.")
                
                # [수정] 1,000 단위 콤마 표기를 위해 text_input 사용
                # 초기값(value)에 f-string 포맷팅(f"{val:,}") 적용
                new_cash_str = st.text_input(
                    "현금 잔고 (원)", 
                    value=f"{int(current_cash):,}"
                )
                
                # [변환] 입력된 문자열에서 콤마(,)를 제거하고 정수(int)로 변환
                try:
                    new_cash_input = int(new_cash_str.replace(',', ''))
                except ValueError:
                    new_cash_input = 0  # 잘못된 입력(문자 등) 방지용 기본값

                submit_cash = st.form_submit_button("현금 잔고 업데이트")
                
                if submit_cash:
                    # 현금 데이터 저장
                    cash_data = pd.DataFrame([{
                        'date': datetime.now().strftime('%Y-%m-%d'), 
                        'amount': new_cash_input  # 변환된 정수값 저장
                    }])
                    utils.save_data("cash_balance", cash_data)
                    st.success(f"현금 자산이 {new_cash_input:,}원으로 업데이트되었습니다.")
                    st.rerun()

    # --- [섹션 2: 포트폴리오 현황] ---
    if not tx_df.empty:
        # 1. 주식 보유량 및 평가액 계산
        tx_df['signed_qty'] = tx_df.apply(lambda x: x['quantity'] if x['type'] == 'BUY' else -x['quantity'], axis=1)
        tx_df['invested_amt'] = tx_df.apply(lambda x: x['price'] * x['signed_qty'] if x['type'] == 'BUY' else 0, axis=1)
        
        holdings = tx_df.groupby(['strategy','ticker' ,'name']).agg(
            total_qty=('signed_qty', 'sum'),
            total_invested=('invested_amt', 'sum')
        ).reset_index()
        holdings = holdings[holdings['total_qty'] > 0]
        
        # 현재가 조회 및 평가
        today_date = datetime.today().strftime('%Y-%m-%d')
        # (주의: utils.get_closest_price가 튜플(price, date)을 반환하므로 인덱싱 [0] 필요)
        holdings['current_price'] = holdings['ticker'].apply(lambda x: utils.get_closest_price(x, today_date)[0])
        
        # NoneType 방지 (시세 조회 실패 시 매입가 사용 등 예외처리)
        holdings['current_price'] = holdings['current_price'].fillna(holdings['total_invested']/holdings['total_qty'])
        
        holdings['eval_amt'] = holdings['current_price'] * holdings['total_qty']
        holdings['return_rate'] = ((holdings['eval_amt'] - holdings['total_invested']) / holdings['total_invested']) * 100
        
        # [NEW] 총 자산 계산 (주식 + 현금)
        total_stock_val = holdings['eval_amt'].sum()
        total_assets = total_stock_val + current_cash
        cash_ratio = (current_cash / total_assets * 100) if total_assets > 0 else 0

        # --- [NEW: 자산 현황 대시보드] ---
        st.divider()
        m1, m2, m3 = st.columns(3)
        m1.metric("총 자산 (Total Assets)", f"{int(total_assets):,} 원")
        m2.metric("주식 평가액", f"{int(total_stock_val):,} 원")
        m3.metric("보유 현금 (비중)", f"{int(current_cash):,} 원", f"{cash_ratio:.1f}%")

        ###
        st.divider()
        st.subheader("📈 수익률 그래프")
        metric_type = st.radio(
            "분석 지표 선택",
            ["단순수익률(MWRR)", "IRR(내부수익률/추정)", "CAGR(연평균성장률)"],
            horizontal=True
        )
        
        if not tx_df.empty:
            chart_data = utils.calculate_strategy_daily_performance(tx_df, metric_type)

            if not chart_data.empty:
                y_label_map = {
                    "단순수익률(MWRR)": "누적 수익률 (%)",
                    "CAGR(연평균성장률)": "CAGR (%)",
                    "IRR(내부수익률)": "추정 IRR (%)"
                }
                y_title = y_label_map.get(metric_type, "값")

                chart = alt.Chart(chart_data).mark_line().encode(
                    x=alt.X('date:T', title='기간'),
                    y=alt.Y('value:Q', title=y_title),
                    color=alt.Color('strategy:N', title='전략'),
                    tooltip=['date', 'strategy', alt.Tooltip('value', format='.2f')]
                ).properties(height=400).interactive()

                st.altair_chart(chart, use_container_width=True)
            else:
                st.info("표시할 수익률 데이터가 충분하지 않습니다.")
        
        ###
        st.divider()
        col_chart, col_table = st.columns([1, 2])
        
        with col_chart:
            st.subheader("자산 배분 현황")
            # [NEW] 현금을 포함한 전략별 비중 계산
            strat_group = holdings.groupby('strategy')['eval_amt'].sum().reset_index()
            
            # 현금 데이터 추가
            if current_cash > 0:
                cash_row = pd.DataFrame({'strategy': ['Cash (현금)'], 'eval_amt': [current_cash]})
                strat_group = pd.concat([strat_group, cash_row], ignore_index=True)
            #print(strat_group)
            fig_pie = px.pie(strat_group, values='eval_amt', names='strategy', hole=0.4,
                             color_discrete_sequence=px.colors.qualitative.Pastel)
            fig_pie.update_traces(textinfo='percent+label')
            st.plotly_chart(fig_pie, use_container_width=True)
        with col_table:
            st.subheader("전략별 보유 종목")
            
            # 1. 데이터 계산 및 정렬 (기존과 동일)
            holdings['avg_price'] = holdings['total_invested'] / holdings['total_qty']
            holdings['strat_total'] = holdings.groupby('strategy')['eval_amt'].transform('sum')
            holdings['weight_in_strat'] = (holdings['eval_amt'] / holdings['strat_total']) * 100
            
            display_df = holdings[['strategy', 'name', 'total_qty', 'avg_price', 'current_price', 'eval_amt', 'return_rate', 'weight_in_strat']].copy()
            display_df = display_df.sort_values(by=['strategy', 'return_rate'], ascending=[True, False])
            display_df.columns = ['전략', '종목명', '보유수량', '평균단가', '현재가', '평가금액', '수익률(%)', '전략 내 비중(%)']

            # 4. 전략별 배경색 지정을 위한 함수 정의
            def apply_strategy_color(df):
                # 전략 리스트를 가져와서 각각의 전략에 고유한 색상 매핑
                strategies = df['전략'].unique()
                # 부드러운 파스텔톤 색상 리스트
                colors = ['rgba(100, 150, 255, 0.1)', 'rgba(255, 165, 0, 0.1)', 'rgba(150, 255, 150, 0.1)', 'rgba(255, 100, 255, 0.1)']
                color_map = {strat: colors[i % len(colors)] for i, strat in enumerate(strategies)}
                
                # 데이터프레임과 동일한 크기의 빈 스타일 시트 생성
                style_df = pd.DataFrame('', index=df.index, columns=df.columns)
                
                # '전략' 컬럼의 값에 따라 배경색 적용
                for strat, color in color_map.items():
                    mask = df['전략'] == strat
                    style_df.loc[mask, :] = f'background-color: {color}'
                
                return style_df

            # 5. 스타일 적용 및 출력
            styled_df = display_df.style\
                .format({
                    '평균단가': '{:,.0f}',
                    '현재가': '{:,.0f}',
                    '평가금액': '{:,.0f}',
                    '수익률(%)': '{:+.2f}%',
                    '전략 내 비중(%)': '{:.1f}%'
                })\
                .apply(apply_strategy_color, axis=None)\
                .bar(subset=['수익률(%)'], color=['#d65f5f', '#5fba7d'], align='mid')\

            st.dataframe(
                styled_df,
                use_container_width=True,
                hide_index=True
            )

        ###
        st.divider()
        st.subheader("📜 최근 거래 내역")
        st.dataframe(tx_df.sort_values(by="date", ascending=False).head(10), use_container_width=True)