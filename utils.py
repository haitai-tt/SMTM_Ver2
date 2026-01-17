import os
import sqlite3
import pandas as pd
import FinanceDataReader as fdr
from datetime import datetime, timedelta

# --- [Constants & File Paths] ---
DATA_DIR = "data"
DB_PATH = os.path.join(DATA_DIR, "market.db")
FILES = {
    "goals": os.path.join(DATA_DIR, "goals.csv"),
    "transactions": os.path.join(DATA_DIR, "portfolio_transactions.csv"),
    "cash_balance": os.path.join(DATA_DIR, "cash_balance.csv"),
    # tickers는 이제 DB 내부 테이블로 관리할 수도 있지만, 
    # 사용자 편의(Excel 편집 등)를 위해 CSV로 유지하고 DB와 동기화하는 방식을 택함
    "tickers": os.path.join(DATA_DIR, "tickers.csv") ,
    "portfolio_settings": os.path.join(DATA_DIR, "portfolio_settings.csv")
}

# --- [Database Connection] ---
def get_db_connection():
    """SQLite DB 연결 객체 반환"""
    conn = sqlite3.connect(DB_PATH)
    return conn

def init_data():
    """데이터 디렉토리, CSV, DB 테이블 초기화"""
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)
    
    # 1. Tickers CSV 초기화 (Name 추가, FX 자동 추가)
    if not os.path.exists(FILES["tickers"]):
        df = pd.DataFrame({
            "Symbol": ["SPY", "SCHD", "005930", "USD/KRW"],
            "Market": ["US", "US", "KR", "FX"],
            "Name": ["SPDR S&P 500", "Schwab US Dividend", "Samsung Elec", "USD/KRW Exchange Rate"]
        })
        df.to_csv(FILES["tickers"], index=False)
    else:
        # 기존 파일이 있어도 USD/KRW가 없으면 강제 추가 (필수 데이터)
        df = pd.read_csv(FILES["tickers"])
        if "USD/KRW" not in df['Symbol'].values:
            new_row = pd.DataFrame([{"Symbol": "USD/KRW", "Market": "FX", "Name": "USD/KRW Exchange Rate"}])
            df = pd.concat([df, new_row], ignore_index=True)
            df.to_csv(FILES["tickers"], index=False)

    # 2. SQLite DB 테이블 생성
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 시세 데이터 테이블 (Date, Symbol 복합 인덱스로 중복 방지 및 조회 속도 향상)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS market_data (
            date TEXT,
            symbol TEXT,
            name TEXT,
            market TEXT,
            close REAL,
            PRIMARY KEY (date, symbol)
        )
    ''')
    
    # 인덱스 생성 (조회 성능 최적화)
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_symbol ON market_data (symbol)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_date ON market_data (date)')
    
    conn.commit()
    conn.close()

    # (기타 목표, 트랜잭션 파일 초기화는 기존과 동일)
    if not os.path.exists(FILES["goals"]):
        # ... (기존 코드 생략)
        pd.DataFrame([{"target_amount": 3000000000, "years_left": 25, "expected_return": 10.0, "annual_invest": 40000000, "current_assets": 400000000, "inflation_rate": 2.5}]).to_csv(FILES["goals"], index=False)
    if not os.path.exists(FILES["transactions"]):
        # ... (기존 코드 생략)
        pd.DataFrame(columns=["date", "strategy", "ticker", "type", "price", "quantity"]).to_csv(FILES["transactions"], index=False)

def load_data(key):
    if not os.path.exists(FILES[key]):
        # 파일이 없을 경우 빈 DataFrame 반환 (예외 처리)
        if key == "tickers":
            return pd.DataFrame(columns=["Symbol", "Name", "Market"])
        return pd.DataFrame()
    return pd.read_csv(FILES[key], dtype={'ticker': str})

def save_data(key, df):
    df.to_csv(FILES[key], index=False)

# --- [DB IO Functions] ---
def save_to_db(df):
    """DataFrame을 DB에 저장 (Upsert 구현: 중복 시 업데이트)"""
    if df.empty: return
    
    conn = get_db_connection()
    try:
        # SQLite의 INSERT OR REPLACE를 사용하여 중복 키(Date+Symbol) 발생 시 덮어쓰기
        # pandas to_sql은 Upsert를 기본 지원하지 않으므로 executemany 사용
        data = df[['Date', 'Symbol', 'Name', 'Market', 'Close']].values.tolist()
        conn.executemany('''
            INSERT OR REPLACE INTO market_data (date, symbol, name, market, close) 
            VALUES (?, ?, ?, ?, ?)
        ''', data)
        conn.commit()
    except Exception as e:
        print(f"DB Save Error: {e}")
    finally:
        conn.close()

def get_market_data_count():
    """저장된 데이터 건수 조회"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM market_data")
        count = cursor.fetchone()[0]
        return count
    except:
        return 0
    finally:
        conn.close()

def get_last_date(symbol):
    """특정 심볼의 마지막 저장 날짜 조회"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(date) FROM market_data WHERE symbol = ?", (symbol,))
        result = cursor.fetchone()
        return result[0] if result[0] else None
    finally:
        conn.close()

def fetch_ticker_data(symbol, name, market, start_date, end_date):
    """개별 종목 데이터 다운로드 및 정규화 (인덱스 처리 강화)"""
    try:
        # 1. FDR로 데이터 다운로드
        df = fdr.DataReader(symbol, start_date, end_date)
        
        if df.empty:
            return pd.DataFrame()

        # --- [Critical Fix: 날짜 인덱스 처리] ---
        # 사용자 로그처럼 날짜가 Index에 있는 경우 처리
        if isinstance(df.index, pd.DatetimeIndex):
            # 인덱스 이름을 명시적으로 'Date'로 지정
            df.index.name = 'Date'
            # 인덱스를 컬럼으로 변환 (이제 컬럼명이 무조건 'Date'가 됨)
            df = df.reset_index()
        
        # 만약 인덱스가 DatetimeIndex가 아니었는데, 'Date' 컬럼이 없고 'index' 컬럼만 있는 경우 대비
        if 'Date' not in df.columns and 'index' in df.columns:
             # 'index' 컬럼이 날짜 데이터인지 확인 후 변경
             try:
                 pd.to_datetime(df['index']) # 변환 테스트
                 df = df.rename(columns={'index': 'Date'})
             except:
                 pass
        # ----------------------------------------

        # 2. 컬럼명 정규화 (공백 제거 및 대소문자 매핑 준비)
        df.columns = [str(c).strip() for c in df.columns]

        # 3. 'Date' 컬럼 최종 확인
        # 위에서 처리를 했으므로 'Date' 컬럼이 있어야 함.
        # 혹시 '날짜' 등으로 되어 있는 경우를 위해 한 번 더 매핑
        col_mapping = {
            '날짜': 'Date', 'date': 'Date', 'DATE': 'Date'
        }
        df = df.rename(columns=col_mapping)

        if 'Date' not in df.columns:
            # 여전히 날짜를 못 찾으면 스킵
            print(f"Skipping {symbol}: No Date column found.")
            return pd.DataFrame()

        # 4. 날짜 포맷 통일 (YYYY-MM-DD)
        df['Date'] = pd.to_datetime(df['Date']).dt.strftime('%Y-%m-%d')

        # 5. 종가(Close) 컬럼 처리
        # 환율(Price), 수정주가(Adj Close), 금리(Rate) 등을 모두 'Close'로 통합
        if 'Adj Close' in df.columns:
            # 1순위: 수정주가가 있으면 이걸 'Close'로 덮어씁니다.
            # (기존 Close가 있더라도 Adj Close 값으로 교체됨)
            df['Close'] = df['Adj Close']
            
        elif 'Close' in df.columns:
            # 2순위: 이미 Close가 있고 Adj Close가 없으면 그대로 둡니다.
            pass
            
        elif 'Price' in df.columns:
            # 3순위: Price(환율 등)를 Close로 변경
            df = df.rename(columns={'Price': 'Close'})
            
        elif 'PRICE' in df.columns:
            df = df.rename(columns={'PRICE': 'Close'})
            
        elif '종가' in df.columns:
            df = df.rename(columns={'종가': 'Close'})
            
        elif 'Rate' in df.columns:
            df = df.rename(columns={'Rate': 'Close'})

        # 'Close' 컬럼이 없는 경우 (Open/High/Low 등은 있는데 Close가 없는 특이 케이스)
        if 'Close' not in df.columns:
            # 'Close'가 없으면 원본의 'Close'와 가장 유사한 컬럼을 찾음
            # (이미 위에서 매핑했으므로 여기선 'Close' 자체가 없으면 데이터 가치 없음)
            print(f"Skipping {symbol}: No Close price column.")
            return pd.DataFrame()

        # 6. 메타데이터 추가
        df['Symbol'] = symbol
        df['Name'] = name
        df['Market'] = market
        
        # 7. 최종 반환
        return df[['Date', 'Symbol', 'Name', 'Market', 'Close']]
        
    except Exception as e:
        print(f"Error fetching {symbol}: {e}")
        return pd.DataFrame()

def run_smart_update(update_type='incremental'):
    """스마트 업데이트 로직 (SQLite 적용)"""
    tickers_df = load_data("tickers")
    today = datetime.now().strftime('%Y-%m-%d')
    start_date_global = "2000-01-01" # 넉넉한 과거 데이터
    
    total_updated = 0
    messages = []

    # 진행률 표시를 위해 리스트화
    tasks = []
    
    for _, row in tickers_df.iterrows():
        sym, name, mkt = row['Symbol'], row['Name'], row['Market']
        
        # 업데이트 시작일 결정
        target_start_date = start_date_global
        last_date = get_last_date(sym)
        
        should_update = False
        
        if update_type == 'all':
            should_update = True
        elif update_type == 'new':
            if not last_date: # 데이터가 없으면 신규
                should_update = True
        elif update_type == 'incremental':
            if not last_date:
                should_update = True
            else:
                # 마지막 날짜가 오늘보다 과거면 업데이트
                last_dt = datetime.strptime(last_date, '%Y-%m-%d')
                if last_dt < datetime.now() - timedelta(days=1):
                    target_start_date = (last_dt + timedelta(days=1)).strftime('%Y-%m-%d')
                    should_update = True
        
        if should_update:
            tasks.append((sym, name, mkt, target_start_date))

    if not tasks:
        return 0, "업데이트 대상이 없습니다."
    
    # 실행
    for sym, name, mkt, s_date in tasks:
        df = fetch_ticker_data(sym, name, mkt, s_date, today)
        if not df.empty:
            save_to_db(df) # CSV 저장 대신 DB Insert
            total_updated += 1
            
    return total_updated, f"{len(tasks)}개 대상 중 {total_updated}개 성공"

# --- [Financial Math Logic] ---
def calculate_compound_interest(principal, annual_add, years, rate):
    """복리 계산 함수 (연말 납입 가정)"""
    future_value = principal * ((1 + rate/100) ** years)
    for i in range(1, years + 1):
        future_value += annual_add * ((1 + rate/100) ** (years - i))
    return future_value

# def get_current_price(ticker):
#     """FinanceDataReader를 이용한 현재가 조회 (에러 시 0 반환)"""
#     try:
#         # 최근 데이터 조회 (속도를 위해 기간 단축 가능)
#         df = fdr.DataReader(ticker, start=datetime.now().year - 1) 
#         return df['Close'].iloc[-1]
#     except:
        # return 0
    
# --- [New Feature 1: Ticker List for UI] ---
def get_ticker_selection_list():
    """
    UI의 SelectBox를 위한 티커 리스트 반환
    Format: "Symbol | Name (Market)"
    Return: List of strings
    """
    try:
        df = load_data("tickers")
        if df.empty:
            return []
        
        # 가독성을 위해 포맷팅 (예: AAPL | Apple Inc. (US))
        # 데이터프레임의 각 행을 순회하며 문자열 리스트 생성
        selection_list = df.apply(
            lambda x: f"{x['Symbol']} | {x['Name']} ({x['Market']})", axis=1
        ).tolist()
        return selection_list
    except Exception as e:
        print(f"Error loading ticker list: {e}")
        return []

# --- [New Feature 2: Auto Price Logic] ---
def get_closest_price(symbol, target_date):
    """
    특정 날짜의 종가를 조회하되, 데이터가 없으면 
    가장 가까운 '과거' 거래일의 종가를 조회 (Fallback Logic)
    
    Returns: (price, found_date) or (None, None)
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 쿼리 설명:
        # 1. 해당 Symbol의 데이터 중
        # 2. 입력된 날짜(target_date)보다 작거나 같은 날짜를 찾고
        # 3. 날짜 내림차순(최신순)으로 정렬하여
        # 4. 가장 첫 번째(LIMIT 1) 데이터를 가져옴.
        # -> 이렇게 하면 당일 데이터가 있으면 당일 것이, 없으면 가장 가까운 과거 데이터가 선택됨.
        query = """
            SELECT close, date 
            FROM market_data 
            WHERE symbol = ? AND date <= ? 
            ORDER BY date DESC 
            LIMIT 1
        """
        # target_date가 datetime 객체라면 string으로 변환
        if isinstance(target_date, datetime) or hasattr(target_date, 'strftime'):
            target_date_str = target_date.strftime('%Y-%m-%d')
        else:
            target_date_str = str(target_date)

        cursor.execute(query, (symbol, target_date_str))
        result = cursor.fetchone()
        
        if result:
            price = result[0]
            found_date = result[1]
            return price, found_date
        else:
            return None, None
            
    except Exception as e:
        print(f"Error finding price for {symbol}: {e}")
        return None, None
    finally:
        conn.close()

def calculate_book_value(group):
    # 각 종목별로 평단가와 보유 원금을 계산하기 위한 변수
    avg_price = 0
    current_qty = 0
    results = []
    
    for idx, row in group.iterrows():
        qty = row['quantity']
        price = row['price']
        
        if row['type'] == 'BUY':
            # 매수 시: (기존총액 + 신규매수액) / (기존수량 + 신규수량) = 평단가 갱신
            total_amt = (avg_price * current_qty) + (price * qty)
            current_qty += qty
            avg_price = total_amt / current_qty if current_qty > 0 else 0
            
            # 매수 시 invested_amt는 매수 금액 그대로 (+양수)
            invested_effect = price * qty
            
        else: # SELL
            # 매도 시: 평단가는 변하지 않음. 수량만 감소.
            # invested_amt는 '평단가 * 매도수량' 만큼 차감 (-음수)
            invested_effect = -(avg_price * qty)
            current_qty -= qty
        
        results.append(invested_effect)
    
    group['invested_amt_book'] = results
    return group
def _expand_daily_positions(tx_df, date_range):
    """
    [Internal] 트랜잭션을 기반으로 (날짜 x 전략 x 종목)별 일별 보유 수량을 전개합니다.
    """
    # 1. 유니크한 (전략, 종목) 쌍 추출
    unique_assets = tx_df[['strategy', 'ticker']].drop_duplicates()
    
    # 2. 모든 날짜에 자산 쌍 배치 (Cross Join 유사 로직)
    dates_df = pd.DataFrame({'date': date_range})
    
    # Pandas 1.2+ 에서는 how='cross' 사용 가능, 호환성을 위해 key merge 사용
    dates_df['key'] = 1
    unique_assets['key'] = 1
    base_df = pd.merge(dates_df, unique_assets, on='key').drop('key', axis=1)
    
    # 3. 일별 수량 변동 집계
    daily_qty = tx_df.groupby(['date', 'strategy', 'ticker'])['signed_qty'].sum().reset_index()
    
    # 4. 병합 및 누적 수량(Cumulative Sum) 계산
    df_expanded = pd.merge(base_df, daily_qty, on=['date', 'strategy', 'ticker'], how='left').fillna(0)
    df_expanded['cum_qty'] = df_expanded.groupby(['strategy', 'ticker'])['signed_qty'].cumsum()
    
    return df_expanded

def _fetch_market_prices(tickers, start_date):
    """
    [Internal] DB에서 필요한 종목들의 시세 데이터를 가져옵니다.
    """
    if len(tickers) == 0:
        return pd.DataFrame(columns=['date', 'ticker', 'close'])

    conn = get_db_connection()
    try:
        # 파라미터 바인딩 생성
        placeholders = ','.join(['?'] * len(tickers))
        query = f"""
            SELECT date, symbol as ticker, close 
            FROM market_data
            WHERE date >= ? AND symbol IN ({placeholders})
            ORDER BY date
        """
        # 튜플 언패킹하여 전달
        market_df = pd.read_sql(query, conn, params=(start_date.date(), *tickers))
        market_df['date'] = pd.to_datetime(market_df['date'])
        return market_df
    except Exception as e:
        print(f"Market Data Error: {e}") # 로깅 필요
        return pd.DataFrame(columns=['date', 'ticker', 'close'])
    finally:
        conn.close()

def calculate_strategy_daily_performance(tx_df, metric_type):
    """
    [Main] 트랜잭션 데이터를 입력받아 전략별 일별 성과 지표(DataFrame)를 반환합니다.
    """
    if tx_df.empty:
        return pd.DataFrame()

    # 1. 전처리 (부호 있는 수량 및 투자금 계산)
    tx_df = tx_df.copy()
    tx_df['date'] = pd.to_datetime(tx_df['date'])
    tx_df['signed_qty'] = tx_df.apply(lambda x: x['quantity'] if x['type'] == 'BUY' else -x['quantity'], axis=1)
    tx_df['net_invest'] = tx_df['price'] * tx_df['signed_qty']

    # 2. 날짜 범위 설정
    min_date = tx_df['date'].min()
    max_date = datetime.now()
    date_range = pd.date_range(start=min_date, end=max_date, freq='D')

    # 3. 일별 보유 현황 전개 (Phase 1)
    df_pos = _expand_daily_positions(tx_df, date_range)

    # 4. 시세 데이터 매핑 (Phase 1 - Market Data)
    tickers = df_pos['ticker'].unique()
    market_df = _fetch_market_prices(tickers, min_date)
    
    # merge_asof를 위한 정렬
    df_pos = df_pos.sort_values('date')
    market_df = market_df.sort_values('date')
    
    # Backward search로 종가 매핑
    df_val = pd.merge_asof(df_pos, market_df, on='date', by='ticker', direction='backward')
    df_val['close'] = df_val['close'].fillna(0)
    df_val['eval_amt'] = df_val['cum_qty'] * df_val['close']

    # 5. 전략별 집계 (Phase 2)
    # 일별 평가금
    daily_eval = df_val.groupby(['date', 'strategy'])['eval_amt'].sum().reset_index()
    # 일별 투자원금 변동
    daily_inv = tx_df.groupby(['date', 'strategy'])['net_invest'].sum().reset_index()

    # 결과 프레임 생성
    strategies = tx_df['strategy'].unique()
    idx = pd.MultiIndex.from_product([date_range, strategies], names=['date', 'strategy'])
    df_final = pd.DataFrame(index=idx).reset_index()

    df_final = pd.merge(df_final, daily_inv, on=['date', 'strategy'], how='left').fillna(0)
    df_final = pd.merge(df_final, daily_eval, on=['date', 'strategy'], how='left').fillna(0)
    
    # 누적 투자원금
    df_final['cum_invested'] = df_final.groupby('strategy')['net_invest'].cumsum()
    df_final['days_elapsed'] = (df_final['date'] - min_date).dt.days

    # 6. 지표(Metric) 계산 (Phase 3)
    epsilon = 1e-9

    if metric_type == "단순수익률(MWRR)":
        df_final['value'] = df_final.apply(
            lambda x: ((x['eval_amt'] - x['cum_invested']) / (x['cum_invested'] + epsilon) * 100)
            if x['cum_invested'] > 0 else 0, axis=1
        )
    
    elif metric_type == "CAGR(연평균성장률)":
        def calc_cagr(row):
            if row['cum_invested'] <= 0 or row['days_elapsed'] < 30:
                return 0
            total_ret = row['eval_amt'] / (row['cum_invested'] + epsilon)
            years = row['days_elapsed'] / 365.0
            return (pow(total_ret, 1/years) - 1) * 100
        df_final['value'] = df_final.apply(calc_cagr, axis=1)

    else: # IRR (Modified Dietz)
        df_final['gain'] = df_final['eval_amt'] - df_final['cum_invested']
        df_final['avg_capital'] = df_final.groupby('strategy')['cum_invested'].expanding().mean().reset_index(level=0, drop=True)
        df_final['value'] = df_final.apply(
            lambda x: (x['gain'] / (x['avg_capital'] + epsilon) * 100) 
            if x['avg_capital'] > 0 else 0, axis=1
        )

    # 투자 시작 전 데이터 제거
    return df_final[df_final['cum_invested'] > 0]

def load_portfolio_settings():
    """
    저장된 포트폴리오 설정을 불러옵니다.
    Return: {'전략명': ['Ticker1', 'Ticker2', ...], ...}
    """
    if not os.path.exists(FILES["portfolio_settings"]):
        return {}
    
    try:
        df = pd.read_csv(FILES["portfolio_settings"])
        # 데이터프레임을 딕셔너리로 변환 (Strategy -> list of Tickers)
        settings = df.groupby('strategy')['ticker'].apply(list).to_dict()
        return settings
    except Exception as e:
        print(f"Error loading settings: {e}")
        return {}

def save_portfolio_settings(settings_dict):
    """
    현재 포트폴리오 구성을 CSV로 저장합니다.
    Input: {'전략명': ['Ticker1', 'Ticker2'], ...}
    """
    data_rows = []
    for strategy, tickers in settings_dict.items():
        for ticker in tickers:
            data_rows.append({'strategy': strategy, 'ticker': ticker})
            
    df = pd.DataFrame(data_rows)
    df.to_csv(FILES["portfolio_settings"], index=False)

def get_ticker_name_map():
    """
    [Helper] Symbol -> Name 매핑 딕셔너리를 반환합니다.
    """
    try:
        df = load_data("tickers")
        if df.empty:
            return {}
        # Symbol을 Key로, Name을 Value로 변환
        return df.set_index('Symbol')['Name'].to_dict()
    except Exception as e:
        print(f"매핑 데이터 로드 실패: {e}")
        return {}

def get_ticker_name(tickers):
    """
    [General] 티커(Symbol)를 종목명(Name)으로 변환합니다.
    - 입력이 문자열이면: 변환된 문자열 반환
    - 입력이 리스트면: 변환된 문자열 리스트 반환
    - 매핑 정보가 없으면 원래 티커(Symbol)를 그대로 반환 (Fallback)
    """
    mapping = get_ticker_name_map()
    
    # 1. 입력이 리스트인 경우
    if isinstance(tickers, list):
        return [mapping.get(t, t) for t in tickers]
    
    # 2. 입력이 단일 문자열인 경우
    return mapping.get(tickers, tickers)