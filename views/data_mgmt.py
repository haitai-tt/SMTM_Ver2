import streamlit as st
import pandas as pd
import utils

def render_data():
    st.header("💾 데이터 관리 및 업데이트 (DB 기반)")
    
    tickers_df = utils.load_data("tickers")
    
    # --- [섹션 1: 종목 관리] ---
    col1, col2 = st.columns([1.5, 1])
    with col1:
        st.subheader("관리 종목 리스트")
        st.dataframe(tickers_df, use_container_width=True, height=300)
        
    with col2:
        st.subheader("종목 추가")
        with st.form("add_ticker_form"):
            new_symbol = st.text_input("종목 코드 (Symbol)", placeholder="예: AAPL, 005930, USD/KRW")
            new_name = st.text_input("종목명 (Name)")
            new_market = st.selectbox("시장 (Market)", ["US", "KR", "FX"])
            
            if st.form_submit_button("리스트에 추가"):
                if new_symbol and new_symbol not in tickers_df['Symbol'].values:
                    if not new_name: new_name = new_symbol
                    
                    new_row = pd.DataFrame([{
                        "Symbol": new_symbol, 
                        "Name": new_name, 
                        "Market": new_market
                    }])
                    
                    updated_tickers = pd.concat([tickers_df, new_row], ignore_index=True)
                    utils.save_data("tickers", updated_tickers)
                    st.success(f"[{new_symbol}] 추가 완료")
                    st.rerun()
                elif new_symbol in tickers_df['Symbol'].values:
                    st.warning("이미 존재하는 종목입니다.")
                else:
                    st.warning("코드를 입력해주세요.")
                
    st.divider()
    
    # --- [섹션 2: DB 데이터 업데이트] ---
    st.subheader("📊 시세 데이터 동기화 (SQLite DB)")
    
    # DB 상태 확인
    db_count = utils.get_market_data_count()
    st.metric("현재 저장된 데이터 Row 수", f"{db_count:,} 건")
    
    # 업데이트 버튼
    c1, c2, c3 = st.columns(3)
    
    with c1:
        if st.button("🚀 증분 업데이트 (추천)", help="마지막 데이터 이후 날짜만 DB에 추가합니다."):
            with st.spinner("DB 업데이트 중..."):
                count, msg = utils.run_smart_update(update_type='incremental')
                st.success(msg)
                st.rerun()

    with c2:
        if st.button("🆕 신규 종목만 받기"):
            with st.spinner("신규 데이터 다운로드 중..."):
                count, msg = utils.run_smart_update(update_type='new')
                st.success(msg)
                st.rerun()

    with c3:
        if st.button("⚠️ 전체 다시 받기 (Reset)", help="기존 DB 날짜 무시하고 전체 구간을 덮어씁니다."):
            with st.spinner("전체 데이터 재구축 중..."):
                count, msg = utils.run_smart_update(update_type='all')
                st.success(msg)
                st.rerun()

    # --- [데이터 미리보기 (DB Query)] ---
    with st.expander("데이터 미리보기 (최신 100건 조회)"):
        conn = utils.get_db_connection()
        try:
            # SQL로 빠르게 조회
            query = """
            SELECT symbol, name, market, MAX(date), close
            FROM market_data
            GROUP BY symbol;
            """
            df_view = pd.read_sql(query, conn)
            st.dataframe(df_view, use_container_width=True)
        except Exception as e:
            st.error(f"데이터 조회 실패: {e}")
        finally:
            conn.close()