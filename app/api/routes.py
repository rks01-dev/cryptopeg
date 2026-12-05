from decimal import Decimal, localcontext
from fastapi import APIRouter, HTTPException, Body

from app.schemas.conversion import ConversionRequest, ConversionResponse
from app.services.rates import RateUnavailable, conversion_rate, currencies, rates_for
from app.services.ai_currency import identify_currencies

router = APIRouter(prefix="/api/v1")


@router.get("/currencies")
async def get_currencies():
    return {"currencies": await currencies()}


@router.get("/rates/{base_currency}")
async def get_rates(base_currency: str):
    try:
        return await rates_for(base_currency)
    except RateUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Rate provider is temporarily unavailable") from exc


@router.post("/convert", response_model=ConversionResponse)
async def convert(request: ConversionRequest):
    try:
        quote = await conversion_rate(request.from_currency, request.to_currency)
        with localcontext() as context:
            context.prec = 50
            converted_amount = request.amount * quote["rate"]
        return ConversionResponse(
            from_currency=request.from_currency, to_currency=request.to_currency,
            amount=request.amount, converted_amount=converted_amount,
            exchange_rate=quote["rate"], rate_source=quote["source"],
            last_updated=quote["updated"], rate_status=quote["status"],
        )
    except RateUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Rate provider is temporarily unavailable") from exc


@router.post("/ai/identify")
async def ai_identify(payload: dict = Body(...)):
    text = payload.get("text", "")
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(status_code=422, detail="Please enter a request.")
    if len(text) > 200:
        raise HTTPException(status_code=422, detail="Request is too long.")

    try:
        currency_list = await currencies()
        return await identify_currencies(text, currency_list)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Currency identification is temporarily unavailable."
        ) from exc
