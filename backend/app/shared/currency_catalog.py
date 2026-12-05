from __future__ import annotations

from app.shared.result import ErrorDetail, ErrorType, Result


class CurrencyCatalog:
    """ISO 4217 currency codes and their minor-unit exponents (DL-12).

    Amounts are stored as integers in minor units of the home currency; the
    exponent says how many decimal places one major unit has (EUR 2, JPY 0, KWD 3).
    The list covers currencies in circulation; update it when ISO 4217 changes.
    """

    _EXPONENT_0 = frozenset(
        "BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF".split()
    )
    _EXPONENT_3 = frozenset("BHD IQD JOD KWD LYD OMR TND".split())
    _EXPONENT_4 = frozenset("CLF UYW".split())
    _EXPONENT_2 = frozenset(
        """
        AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BMD BND BOB BOV BRL BSD BTN
        BWP BYN BZD CAD CDF CHE CHF CHW COP COU CRC CUP CVE CZK DKK DOP DZD EGP ERN
        ETB EUR FJD FKP GBP GEL GHS GIP GMD GTQ GYD HKD HNL HTG HUF IDR ILS INR IRR
        JMD KES KGS KHR KPW KYD KZT LAK LBP LKR LRD LSL MAD MDL MGA MKD MMK MNT MOP
        MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD PAB PEN PGK PHP PKR
        PLN QAR RON RSD RUB SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP
        SZL THB TJS TMT TOP TRY TTD TWD TZS UAH USD USN UYU UZS VED VES WST XCD XCG
        YER ZAR ZMW ZWG
        """.split()
    )

    def codes(self) -> frozenset[str]:
        return self._EXPONENT_0 | self._EXPONENT_2 | self._EXPONENT_3 | self._EXPONENT_4

    def is_known(self, code: str) -> bool:
        return self.exponent(code).is_success

    def exponent(self, code: str) -> Result[int, ErrorDetail]:
        normalized = code.strip().upper()
        if normalized in self._EXPONENT_2:
            return Result.ok(2)
        if normalized in self._EXPONENT_0:
            return Result.ok(0)
        if normalized in self._EXPONENT_3:
            return Result.ok(3)
        if normalized in self._EXPONENT_4:
            return Result.ok(4)
        return Result.fail(
            ErrorType.VALIDATION_ERROR,
            ErrorDetail(code="invalid_input", message="Unknown currency code.", details={"field": "currency"}),
        )
