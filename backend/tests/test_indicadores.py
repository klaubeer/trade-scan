import numpy as np
import pandas as pd
import pytest

from backend.indicadores.calculos import (
    calcular_atr_diario,
    calcular_gap_abertura,
    calcular_ifr2,
    calcular_mm200,
    calcular_mme9,
    calcular_range_acumulado,
    enriquecer_dataframe,
)


def _df_close(valores):
    return pd.DataFrame({"close": [float(v) for v in valores]})


def _candles(dias):
    """dias: lista de listas de (open, high, low, close); 1 candle por minuto."""
    linhas = []
    for i, candles in enumerate(dias):
        base = pd.Timestamp("2024-03-04 09:00") + pd.Timedelta(days=i)
        for j, (o, h, l, c) in enumerate(candles):
            linhas.append(
                {"datetime": base + pd.Timedelta(minutes=j),
                 "open": o, "high": h, "low": l, "close": c}
            )
    return pd.DataFrame(linhas)


# --- IFR2 -------------------------------------------------------------------

def test_ifr2_so_altas_e_100():
    ifr = calcular_ifr2(_df_close([1, 2, 3, 4, 5]))
    assert ifr.iloc[-1] == 100.0
    assert ifr.iloc[2:].eq(100.0).all()


def test_ifr2_so_quedas_e_0():
    ifr = calcular_ifr2(_df_close([5, 4, 3, 2, 1]))
    assert ifr.iloc[-1] == 0.0


def test_ifr2_preco_parado_fica_indefinido():
    ifr = calcular_ifr2(_df_close([10, 10, 10, 10]))
    assert ifr.isna().all()


def test_ifr2_fica_entre_0_e_100_e_reage_a_reversao():
    ifr = calcular_ifr2(_df_close([10, 11, 12, 11, 10, 9]))
    validos = ifr.dropna()
    assert ((validos >= 0) & (validos <= 100)).all()
    assert ifr.iloc[2] == 100.0
    assert ifr.iloc[-1] < 20


# --- Médias móveis ----------------------------------------------------------

def test_mm200_so_existe_com_200_candles():
    mm = calcular_mm200(_df_close(range(1, 251)))
    assert mm.iloc[:199].isna().all()
    assert mm.iloc[199] == pytest.approx(100.5)  # média de 1..200


def test_mme9_primeiro_valor_apos_9_candles():
    mme = calcular_mme9(_df_close([10] * 12))
    assert mme.iloc[:8].isna().all()
    assert mme.iloc[8:].eq(10).all()


# --- Contexto diário --------------------------------------------------------

def test_gap_abertura_so_no_primeiro_candle_do_dia():
    df = _candles([
        [(100, 105, 99, 104), (104, 106, 103, 105)],
        [(108, 110, 107, 109), (109, 111, 108, 110)],
    ])
    gap = calcular_gap_abertura(df)
    assert np.isnan(gap.iloc[0])      # 1º dia: sem fechamento anterior
    assert gap.iloc[2] == 3           # 108 - 105
    assert np.isnan(gap.iloc[1]) and np.isnan(gap.iloc[3])


def test_range_acumulado_cresce_dentro_do_dia_e_reinicia_no_proximo():
    df = _candles([
        [(100, 101, 99, 100), (100, 103, 98, 102)],
        [(200, 201, 199, 200)],
    ])
    r = calcular_range_acumulado(df)
    assert r.iloc[0] == pytest.approx(2.0)   # (101-99)/100*100
    assert r.iloc[1] == pytest.approx(5.0)   # (103-98)/100*100
    assert r.iloc[2] == pytest.approx(1.0)   # reiniciou: (201-199)/200*100


def test_atr_diario_nao_usa_dados_do_proprio_dia():
    # 20 dias de 1 candle; o último dia tem um range gigante.
    dias = [[(100, 102, 98, 100)] for _ in range(19)] + [[(100, 200, 0, 100)]]
    df = _candles(dias)
    atr = calcular_atr_diario(df, periodo=14)
    assert atr.iloc[-1] == pytest.approx(4.0)  # ATR até o dia anterior, sem o range de 200


# --- Pipeline completo ------------------------------------------------------

def test_enriquecer_dataframe_adiciona_colunas_sem_alterar_ohlc():
    df = _candles([
        [(100, 105, 99, 104), (104, 106, 103, 105)],
        [(108, 110, 107, 109), (109, 111, 108, 110)],
    ])
    out = enriquecer_dataframe(df)
    for col in ("mm200", "mme9", "ifr2", "gap_abertura", "adx", "atr_diario",
                "pavio_superior", "pavio_inferior", "range_candle"):
        assert col in out.columns
    pd.testing.assert_frame_equal(out[df.columns], df)
    assert out.loc[0, "pavio_superior"] == 1   # 105 - max(100, 104)
    assert out.loc[0, "pavio_inferior"] == 1   # min(100, 104) - 99
