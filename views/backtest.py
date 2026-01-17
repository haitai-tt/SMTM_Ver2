import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import utils 
from datetime import datetime, timedelta

def render_backtest():
    st.header("🧪 포트폴리오 백테스트 (Backtest)")
    st.info("선택한 전략들의 통합 포트폴리오와 벤치마크의 과거 성과를 비교합니다.")

    # --- [1. 데이터 로드] ---
    tx_df = utils.load_data("transactions")
    
    if tx_df.empty:
        st.warning("거래 내역이 없어 백테스트를 진행할 수 없습니다.")
        return

    # --- [NEW: 전략 선택 필터] ---
    # 거래 내역에 존재하는 전략 리스트 추출
    available_strategies = tx_df['strategy'].unique().tolist()
    available_strategies.sort()
    
    # UI: 멀티 셀렉트 박스 (기본값: 전체 선택)
    selected_strategies = st.multiselect(
        "분석할 전략 선택 (다중 선택 가능)",
        options=available_strategies,
        default=available_strategies
    )
    
    if not selected_strategies:
        st.warning("최소 1개 이상의 전략을 선택해주세요.")
        return

    # --- [2. 보유 종목 계산 (필터링 적용)] ---
    # 2-1. 선택된 전략의 데이터만 필터링
    filtered_df = tx_df[tx_df['strategy'].isin(selected_strategies)].copy()
    
    if filtered_df.empty:
        st.warning("선택된 전략에 해당하는 거래 내역이 없습니다.")
        return

    # 2-2. 수량 계산
    filtered_df['signed_qty'] = filtered_df.apply(lambda x: x['quantity'] if x['type'] == 'BUY' else -x['quantity'], axis=1)
    
    # 종목별 현재 보유 수량 집계 (전략이 합쳐짐)
    holdings = filtered_df.groupby('ticker')['signed_qty'].sum()
    holdings = holdings[holdings > 0] # 잔고가 있는 종목만 대상
    
    if holdings.empty:
        st.warning(f"선택된 전략({', '.join(selected_strategies)})에는 현재 보유 중인 주식이 없습니다.")
        return

    active_tickers = holdings.index.tolist()
    
    # --- [3. 백테스트 설정 UI] ---
    col1, col2 = st.columns(2)
    with col1:
        # 기간 설정 (기본 1년)
        start_date = st.date_input("시작일", value=datetime.today() - timedelta(days=365))
    with col2:
        benchmark_ticker = st.text_input("벤치마크 (티커)", value="SPY")

    # --- [4. 실행 로직] ---
    if st.button("백테스트 실행"):
        with st.spinner("DB 데이터 조회 및 시뮬레이션 중..."):
            try:
                # 4-1. 데이터 준비 (DB 연동)
                # 필요한 모든 티커 (내 종목 + 벤치마크)
                all_tickers = list(set(active_tickers + [benchmark_ticker]))
                
                # DB 연결 및 쿼리
                conn = utils.get_db_connection()
                placeholders = ','.join(['?'] * len(all_tickers))
                
                query = f"""
                    SELECT date, symbol, close 
                    FROM market_data 
                    WHERE symbol IN ({placeholders}) AND date >= ?
                    ORDER BY date ASC
                """
                
                # 파라미터 바인딩
                query_params = tuple(all_tickers) + (start_date.strftime('%Y-%m-%d'),)
                df_raw = pd.read_sql(query, conn, params=query_params)
                conn.close()

                # --- [Missing Data Handling: 벤치마크] ---
                found_tickers = df_raw['symbol'].unique() if not df_raw.empty else []
                
                # 벤치마크 데이터가 없으면 다운로드 시도
                if benchmark_ticker not in found_tickers:
                    st.toast(f"ℹ️ '{benchmark_ticker}' 데이터가 DB에 없어 다운로드를 시도합니다...", icon="cloud")
                    
                    today_str = datetime.today().strftime('%Y-%m-%d')
                    start_str = start_date.strftime('%Y-%m-%d')
                    
                    new_data = utils.fetch_ticker_data(benchmark_ticker, benchmark_ticker, "US", start_str, today_str)
                    if not new_data.empty:
                        utils.save_to_db(new_data)
                        # 재조회 없이 기존 df_raw에 병합 (효율성)
                        new_data = new_data[['Date', 'Symbol', 'Close']].rename(columns={'Date':'date', 'Symbol':'symbol', 'Close':'close'})
                        # 날짜 타입 통일 (문자열 -> datetime)
                        new_data['date'] = pd.to_datetime(new_data['date']) 
                        df_raw['date'] = pd.to_datetime(df_raw['date']) # 기존 데이터도 변환 확인
                        
                        df_raw = pd.concat([df_raw, new_data], ignore_index=True)
                    else:
                        st.error(f"❌ 벤치마크 '{benchmark_ticker}' 데이터를 찾을 수 없습니다.")
                        return

                if df_raw.empty:
                    st.error("조회된 시세 데이터가 없습니다.")
                    return

                # --- [데이터 전처리: Pivot] ---
                df_raw['date'] = pd.to_datetime(df_raw['date'])
                
                # 중복 제거 및 Pivot (Index: Date, Col: Symbol)
                df_raw = df_raw.drop_duplicates(subset=['date', 'symbol'], keep='last')
                data = df_raw.pivot(index='date', columns='symbol', values='close').sort_index()
                
                # 결측치 보정 (휴장일 등)
                data = data.ffill().bfill()
                
                # --- [수익률 계산] ---
                
                # A. 벤치마크
                if benchmark_ticker not in data.columns:
                    st.error("벤치마크 데이터 부족으로 비교 불가.")
                    return
                bench_series = data[benchmark_ticker]
                bench_return = (bench_series / bench_series.iloc[0] - 1) * 100
                
                # B. 내 포트폴리오 (선택된 전략 통합)
                # 데이터가 존재하는 종목만 필터링
                valid_tickers = [t for t in active_tickers if t in data.columns]
                
                if not valid_tickers:
                    st.error("보유 종목에 대한 시세 데이터가 DB에 없습니다.")
                    return

                # 현재(Latest) 기준 가치 계산
                latest_prices = data.iloc[-1]
                portfolio_total_value = 0
                weights = {}
                
                # 1. 총 자산 가치 합산 (선택된 전략들의 총합)
                for ticker in valid_tickers:
                    val = latest_prices[ticker] * holdings[ticker]
                    portfolio_total_value += val
                
                if portfolio_total_value == 0:
                    st.error("현재 선택된 자산의 가치가 0원입니다.")
                    return

                # 2. 비중(Weight) 재산정
                # (선택된 전략들 내에서의 비중이 됨)
                for ticker in valid_tickers:
                    weights[ticker] = (latest_prices[ticker] * holdings[ticker]) / portfolio_total_value
                
                # 3. 일별 수익률 가중 평균
                daily_pct_change = data[valid_tickers].pct_change().fillna(0)
                portfolio_daily_ret = daily_pct_change.dot(pd.Series(weights))
                
                # 4. 누적 수익률
                portfolio_cum_ret = (1 + portfolio_daily_ret).cumprod() - 1
                portfolio_cum_ret = portfolio_cum_ret * 100

                # --- [5. 시각화] ---
                fig = go.Figure()

                # 내 포트폴리오
                fig.add_trace(go.Scatter(
                    x=portfolio_cum_ret.index, 
                    y=portfolio_cum_ret, 
                    mode='lines', 
                    name='통합 포트폴리오 (Selected)',
                    line=dict(color='#FF4B4B', width=2)
                ))

                # 벤치마크
                bench_name = utils.get_ticker_name(benchmark_ticker)
                fig.add_trace(go.Scatter(
                    x=bench_return.index, 
                    y=bench_return, 
                    mode='lines', 
                    name=f'벤치마크 ({bench_name})',
                    line=dict(color='#4B4BFF', width=2, dash='dot')
                ))

                fig.update_layout(
                    title="선택 전략 vs 벤치마크 누적 수익률 비교",
                    xaxis_title="기간",
                    yaxis_title="수익률 (%)",
                    hovermode="x unified",
                    template="plotly_white",
                    legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01)
                )

                st.plotly_chart(fig, use_container_width=True)

                # --- [6. 성과 요약] ---
                st.divider()
                c1, c2, c3 = st.columns(3)
                
                my_final = portfolio_cum_ret.iloc[-1]
                bench_final = bench_return.iloc[-1]
                alpha = my_final - bench_final
                
                c1.metric("통합 포트폴리오", f"{my_final:.2f}%")
                c2.metric(f"벤치마크 ({bench_name})", f"{bench_final:.2f}%")
                c3.metric("초과 수익 (Alpha)", f"{alpha:.2f}%p", 
                          delta_color="normal" if alpha > 0 else "inverse")
                
                # 분석 종목 리스트 표시
                valid_names = utils.get_ticker_name(valid_tickers)
                st.caption(f"※ 분석 포함 종목: {', '.join(valid_names)}")
                
                # 선택된 전략 표시
                st.caption(f"※ 적용된 전략: {', '.join(selected_strategies)}")

            except Exception as e:
                st.error(f"백테스트 중 오류가 발생했습니다: {e}")