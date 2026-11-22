import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

SAMPLES = BACKEND.parent / "data" / "samples"

MESSY_CSV = (
    "row;Price;Discount;City;Income;Signup Date;Subscribed;Country;Empty;Notes\n"
    "1;$1,200.50;10%;New York;52000;2023-01-05;yes;US;;Loves the product and tells all friends about it\n"
    "2;$950.00;5%;new york ;NA;2023-02-11;no;US;;Asked for a refund after two weeks of use sadly\n"
    "3;$2,300.00;15%;NEW YORK;61000;2023-03-15;yes;US;;Would like more colours and a cheaper plan option\n"
    "4;$80.00;0%;Boston;?;2023-04-01;no;US;;Support team was quick and very helpful overall\n"
    "5;$1,050.25;10%;Boston;48000;2023-05-20;yes;US;;Uses it daily for work and for personal projects\n"
    "6;$700.00;5%;Bostn;abc;2023-06-30;no;US;;Found the onboarding confusing at first glance\n"
    "7;$1,500.00;20%;Chicago;75000;2023-07-04;yes;US;;Upgraded to premium after the free trial ended\n"
    "8;$640.00;0%;Chicago;N/A;2023-08-19;yes;US;;Recommended it to the whole engineering team\n"
    "9;$1,999.99;25%;Chicago;83000;2023-09-09;no;US;;Cancelled because the price went up this year\n"
    "10;$310.00;5%;Boston;39000;2023-10-10;yes;US;;Happy customer, no complaints to report at all\n"
    "11;$310.00;5%;Boston;39000;2023-10-10;yes;US;;Happy customer, no complaints to report at all\n"
)


@pytest.fixture(scope="session")
def sleep_path() -> Path:
    return SAMPLES / "sleep_health.csv"


@pytest.fixture
def messy_bytes() -> bytes:
    # cp1252 + a non-ASCII character exercises encoding detection.
    return MESSY_CSV.replace("Loves the product", "Loves the café product").encode("cp1252")
