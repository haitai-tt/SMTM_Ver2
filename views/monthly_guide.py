import streamlit as st
import pandas as pd
import utils 
from datetime import datetime

# --- [Helper Function: 현재 포트폴리오 현황 계산] ---
def get_current_portfolio_status():
    """
    Transactions와 Cash를 읽어와 전략별 현재 평가액을 반환합니다.
    Returns: (DataFrame 'strat_group', float 'total_stock_val', float 'current_cash')
    """
    # 1. 데이터 로드
    tx_df = utils.load_data("transactions")
    try:
        cash_df = utils.load_data("cash_balance")
        current_cash = int(cash_df.iloc[-1]['amount']) if not cash_df.empty else 0
    except:
        current_cash = 0

    if tx_df.empty:
        # 거래 내역이 없으면 0으로 리턴
        return pd.DataFrame(columns=['strategy', 'eval_amt']), 0, current_cash

    # 2. 보유 수량 계산
    tx_df['signed_qty'] = tx_df.apply(lambda x: x['quantity'] if x['type'] == 'BUY' else -x['quantity'], axis=1)
    holdings = tx_df.groupby(['strategy', 'ticker']).agg(total_qty=('signed_qty', 'sum')).reset_index()
    holdings = holdings[holdings['total_qty'] > 0] # 잔고 있는 것만

    if holdings.empty:
        return pd.DataFrame(columns=['strategy', 'eval_amt']), 0, current_cash

    # 3. 현재가 적용 및 평가액 계산
    today_str = datetime.now().strftime('%Y-%m-%d')
    eval_data = []
    
    for idx, row in holdings.iterrows():
        price, _ = utils.get_closest_price(row['ticker'], today_str)
        if price is None: price = 0
        
        # 환율 처리 (간이): 종목이 'KR'이 아니면 환율 곱하기
        # 정확히 하려면 utils.load_data("tickers")에서 Market 정보 조회 필요
        # 여기서는 편의상 티커 심볼 길이 등으로 추정하거나, 외부에서 맵을 가져와야 함.
        # *성능을 위해 여기서 한 번 더 Ticker Master를 조회*
        # (실제로는 함수 인자로 받는 게 좋으나 독립성을 위해 내부 호출)
        
        val = price * row['total_qty']
        
        # [환율 적용 로직]
        # 편의상: KRW가 아닌(해외주식) 경우 환율 적용을 위해 외부에서 환율값을 곱해야 함
        # 이 함수는 '평가액(원화)'을 리턴해야 하므로, 아래 메인 로직에서 환율을 넘겨받거나
        # 여기서 간이로 USD/KRW를 조회.
        
        # 우선 원화 환산은 메인 함수에서 처리하도록, 여기서는 '단가 * 수량' 자체(달러면 달러)를 넘기거나
        # *통일성을 위해 여기서 원화로 변환*하는 것이 깔끔함.
        
        # (간단화를 위해: Market 정보 조회가 복잡하므로 외부 로직 참조)
        # 하지만 정확한 리밸런싱을 위해선 원화 가치가 필수.
        # -> 메인 함수에서직접 계산하도록 holdings DF만 리턴하는 게 나을 수도 있으나,
        # -> 요청하신대로 'strat_group'을 만들기 위해 여기서 처리.
        
        eval_data.append({
            'strategy': row['strategy'],
            'ticker': row['ticker'],
            'qty': row['total_qty'],
            'raw_price': price
            # 'market': ... (생략, 메인 루프에서 처리 권장)
        })

    return pd.DataFrame(eval_data), current_cash # Raw Holdings 반환으로 변경 (환율 적용 유연성 확보)


def render_monthly_guide():
    st.header("🛒 월별 매수 가이드 (Monthly Guide)")
    
    # --- [1. 기초 데이터 및 설정 로드] ---
    try:
        # 1-1. 티커 및 설정 로드
        ticker_master = utils.load_data("tickers")
        ticker_map = ticker_master.set_index('Symbol').to_dict('index') if not ticker_master.empty else {}
        selection_options = utils.get_ticker_selection_list()
        saved_settings = utils.load_portfolio_settings()
        
        # 1-2. 환율 조회
        today_str = datetime.now().strftime('%Y-%m-%d')
        fx_price, fx_date = utils.get_closest_price("USD/KRW", today_str)
        if fx_price is None: fx_price = 1400.0
        
        # 1-3. 현재 포트폴리오 데이터 가져오기
        raw_holdings_df, current_cash = get_current_portfolio_status()
        
        # 현재 보유 자산(Stock) 원화 평가액 계산
        current_stock_val = 0
        current_strat_vals = {k: 0 for k in ["1.Index Core", "2.All-Weather", "3.Alpha", "4.Dividend"]}
        
        if not raw_holdings_df.empty:
            for i, row in raw_holdings_df.iterrows():
                sym = row['ticker']
                mkt = ticker_map.get(sym, {}).get('Market', 'US')
                
                # 원화 환산 가격
                price_krw = row['raw_price'] if mkt == 'KR' else row['raw_price'] * fx_price
                val_krw = price_krw * row['qty']
                
                current_stock_val += val_krw
                
                # 전략별 합산
                if row['strategy'] in current_strat_vals:
                    current_strat_vals[row['strategy']] += val_krw
                else:
                    # 예외 전략 처리
                    current_strat_vals[row['strategy']] = current_strat_vals.get(row['strategy'], 0) + val_krw

    except Exception as e:
        st.error(f"데이터 로드 중 오류 발생: {e}")
        return

    # --- [2. UI: 입력 및 모드 선택] ---
    with st.expander("⚙️ 포트폴리오 구성 및 예산 설정", expanded=True):
        col_budget, col_mode = st.columns([1, 1])
        
        with col_budget:
            budget_str = st.text_input("이번 달 총 투자금 (원)", value="3,000,000")
            try:
                monthly_budget = int(budget_str.replace(',', ''))
            except:
                monthly_budget = 0
                
        with col_mode:
            calc_mode = st.radio(
                "배분 방식 선택",
                ["단순 적립식 (비율대로 매수)", "리밸런싱 (현재 비중 고려)"],
                help="단순 적립식: 투자금만 비율대로 나눕니다.\n리밸런싱: 전체 자산 비중을 맞추도록 부족한 곳에 더 투자합니다."
            )

        # 전략 비율 정의
        ratios = {
            "1.Index Core": 0.4,
            "2.All-Weather": 0.3,
            "3.Alpha": 0.2,
            "4.Dividend": 0.1
        }
        
        # --- [종목 선택 UI (기존 로직 유지 + 저장 기능)] ---
        st.divider()
        st.caption("전략별 포트폴리오 구성 (변경 시 자동 저장)")
        
        fallback_defaults = {
            "1.Index Core": ["VOO", "QQQM"],
            "2.All-Weather": ["TLT", "GLDM"],
            "3.Alpha": ["SMH", "SCHG"],
            "4.Dividend": ["SCHD"]
        }
        
        current_selection = {}
        has_changes = False
        cols = st.columns(4)
        
        for i, strat_name in enumerate(ratios.keys()):
            with cols[i]:
                # 현재 비중(%) 표시 (리밸런싱 모드일 때 유용)
                curr_val = current_strat_vals.get(strat_name, 0)
                curr_total = current_stock_val + current_cash
                curr_ratio = (curr_val / curr_total * 100) if curr_total > 0 else 0
                
                label_color = "blue" if abs(curr_ratio - ratios[strat_name]*100) < 2 else "red"
                st.markdown(f"**{strat_name}**")
                st.markdown(f"목표: {ratios[strat_name]*100:.0f}% vs 현재: :{label_color}[{curr_ratio:.1f}%]")

                # 종목 선택 로직
                target_tickers = saved_settings.get(strat_name, fallback_defaults.get(strat_name, []))
                default_ui_values = [opt for opt in selection_options for t in target_tickers if opt.startswith(f"{t} |")]
                
                choices = st.multiselect(
                    "종목 선택", options=selection_options, default=default_ui_values,
                    key=f"ms_{i}", label_visibility="collapsed"
                )
                
                selected_symbols = [c.split('|')[0].strip() for c in choices]
                current_selection[strat_name] = selected_symbols
                
                if set(selected_symbols) != set(target_tickers):
                    has_changes = True

    if has_changes:
        utils.save_portfolio_settings(current_selection)

    # --- [3. 핵심 계산 로직] ---
    if monthly_budget > 0:
        st.divider()
        
        # 전체 운용 가능 자산 (기존 주식 + 기존 현금 + 이번달 투자금)
        # *리밸런싱의 기준은 '전체 자산'입니다.*
        total_assets = current_stock_val + current_cash + monthly_budget
        
        plan_data = []
        
        for strat_name, symbols in current_selection.items():
            if not symbols: continue
            
            target_ratio = ratios[strat_name]
            
            if calc_mode == "단순 적립식 (비율대로 매수)":
                # 기존 로직: 이번 달 돈만 쪼개기
                allocated_amt = monthly_budget * target_ratio
                action_msg = "매수"
            else:
                # [NEW] 리밸런싱 로직
                # 1. 이 전략의 목표 금액 계산
                target_amt = total_assets * target_ratio
                
                # 2. 현재 이 전략의 평가액
                current_amt = current_strat_vals.get(strat_name, 0)
                
                # 3. 필요 금액 (Gap)
                gap = target_amt - current_amt
                
                allocated_amt = gap
                action_msg = "매수" if gap >= 0 else "매도(비중축소)"
            
            # 종목별 배분 (N빵)
            # *매도(음수)인 경우에도 수량 계산을 위해 그대로 진행*
            per_ticker_amt = allocated_amt / len(symbols)
            
            for sym in symbols:
                mkt = ticker_map.get(sym, {}).get('Market', 'US')
                name = ticker_map.get(sym, {}).get('Name', sym)
                
                price, p_date = utils.get_closest_price(sym, today_str)
                
                est_qty = 0
                price_display = 0.0
                price_krw = 0.0
                
                if price:
                    price_display = price
                    price_krw = price if mkt == 'KR' else price * fx_price
                    
                    # 수량 계산 (소수점 버림)
                    # 금액이 음수(매도)면 내림(-3.5 -> -4) 대신 올림(-3.5 -> -3) 등으로 처리해야 하나
                    # int()는 0 방향으로 버림하므로 (-3.9 -> -3) 적절함.
                    est_qty = int(per_ticker_amt / price_krw)
                
                # 리스트에 추가 (매도인 경우도 포함)
                # 단, 수량이 0이면 표시하지 않거나 '유지'로 표시
                
                plan_data.append({
                    "전략": strat_name,
                    "종목명": name,
                    "티커": sym,
                    "국가": mkt,
                    "주문금액(원)": per_ticker_amt,
                    "현재가": price_display,
                    "주문수량": est_qty,
                    "구분": "매수" if est_qty > 0 else ("매도" if est_qty < 0 else "-")
                })

        # --- [4. 결과 출력] ---
        if plan_data:
            df_plan = pd.DataFrame(plan_data)
            
            st.subheader(f"📊 {calc_mode} 가이드")
            if calc_mode.startswith("리밸런싱"):
                st.caption(f"총 자산(현금+투자금 포함) {total_assets:,.0f}원 기준으로 목표 비중을 맞춥니다.")
            else:
                st.caption(f"이번 달 투자금 {monthly_budget:,.0f}원을 목표 비율대로 배분합니다.")

            # 포맷팅 함수
            def format_row(row):
                currency = "KRW" if row['국가'] == 'KR' else "USD"
                price_str = f"{row['현재가']:,.0f} 원" if currency == "KRW" else f"{row['현재가']:,.2f} $"
                amt_str = f"{row['주문금액(원)']:,.0f}"
                qty_str = f"{abs(row['주문수량']):,.0f} 주"
                
                color = "black"
                if row['주문수량'] > 0: color = "blue"
                elif row['주문수량'] < 0: color = "red"
                
                return pd.Series([
                    row['전략'], row['종목명'], row['티커'], row['국가'], 
                    amt_str, price_str, qty_str, row['구분']
                ], index=['전략', '종목명', '티커', '국가', '금액(원)', '현재가', '수량', '구분'])

            df_display = df_plan.apply(format_row, axis=1)
            
            # 스타일링 (매수: 파랑, 매도: 빨강)
            st.dataframe(
                df_display.style.map(
                    lambda v: 'color: blue; font-weight: bold;' if v == '매수' else ('color: red; font-weight: bold;' if v == '매도' else 'color: gray;'), 
                    subset=['구분']
                ),
                use_container_width=True, hide_index=True
            )
            
            # 요약 차트 (Sunburst) - 매수 금액 기준 (매도는 제외)
            df_buy_only = df_plan[df_plan['주문수량'] > 0].copy()
            if not df_buy_only.empty:
                import plotly.express as px
                fig = px.sunburst(
                    df_buy_only,
                    path=['전략', '종목명'],
                    values='주문금액(원)',
                    title="금회 매수 비중 시각화",
                    color='전략',
                    color_discrete_sequence=px.colors.qualitative.Pastel
                )
                st.plotly_chart(fig, use_container_width=True)
            elif not df_plan[df_plan['주문수량'] < 0].empty:
                st.warning("⚠️ 이번 달은 매수할 종목이 없고, 리밸런싱을 위한 매도(비중 축소)만 필요합니다.")
            
        else:
            st.info("매매할 내역이 없습니다.")