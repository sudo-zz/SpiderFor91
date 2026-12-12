#!/usr/bin/env python3
"""Single-file crawler.v3; dependencies: requests, beautifulsoup4 (PySocks for SOCKS proxies)."""

CRAWLER_NAME = "BaddiesOnly"
CRAWLER_PROTOCOL = "crawler.v3"
CRAWLER_FEEDS = '[{"id":"latest","label":"最新","default":true},{"id":"hot","label":"最热"},{"id":"top","label":"评分最高"}]'

import argparse
import base64
import datetime
import html
import json
import os
import queue
import re
import ssl
import sys
import threading
import time
import traceback
import unicodedata
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlparse

import requests
import requests.certs
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util import Timeout


USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"

# Official Let's Encrypt Generation Y intermediate certificates (anchored to ISRG Root X1/X2).
# Some origin servers omit these intermediates during TLS handshakes; loading them here lets
# OpenSSL complete the chain against system/certifi roots while keeping full verification enabled.
LETS_ENCRYPT_GEN_Y_INTERMEDIATES = """\
# ISRG Root YR (cross-signed by ISRG Root X1)
-----BEGIN CERTIFICATE-----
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
-----END CERTIFICATE-----
# Let's Encrypt YR1
-----BEGIN CERTIFICATE-----
MIIE2zCCAsOgAwIBAgIRAKICU/FfJpHAXcHOE7m8yk4wDQYJKoZIhvcNAQELBQAw
LjELMAkGA1UEBhMCVVMxDTALBgNVBAoTBElTUkcxEDAOBgNVBAMTB1Jvb3QgWVIw
HhcNMjUwOTAzMDAwMDAwWhcNMjgwOTAyMjM1OTU5WjAzMQswCQYDVQQGEwJVUzEW
MBQGA1UEChMNTGV0J3MgRW5jcnlwdDEMMAoGA1UEAxMDWVIxMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAoVi8X2xCYgMXvJxNPKp/oF13UMgmPABB07VC
LNDtoXmt9luEZNJSBV10VyT1Pz6LD8Zq1d2gc43WNl1AdRrj4sEnazbOiz0nPpmG
Bp2hui49oZtDIY6wdKeZAi5BbNU20CH6RSBBMLSQ9cXrH8dxdv4PAJ45ssGML68U
SE3BsjC2a6cAN9L5CgXVIQi5tfNiTPoFZZ3S0OlXqLmmtdV95udWAb5b6e/F49Di
CsH0Y00Ag72BVIb1hzynmKe+X0mERBTtsb3BwmpV9ipeBjMLoR/D9cHxHQCWoi5l
TmXwY015J5rGelz1nZjJuxc2kioaX29XJBnhMkP531rSdG5uMwIDAQABo4HuMIHr
MA4GA1UdDwEB/wQEAwIBhjATBgNVHSUEDDAKBggrBgEFBQcDATASBgNVHRMBAf8E
CDAGAQH/AgEAMB0GA1UdDgQWBBQfLzW+RhSCzUCxrnksVXj699Ro+zAfBgNVHSME
GDAWgBTe51tg0CJtQCh9Pw0B/qS1UrRRlDAyBggrBgEFBQcBAQQmMCQwIgYIKwYB
BQUHMAKGFmh0dHA6Ly95ci5pLmxlbmNyLm9yZy8wEwYDVR0gBAwwCjAIBgZngQwB
AgEwJwYDVR0fBCAwHjAcoBqgGIYWaHR0cDovL3lyLmMubGVuY3Iub3JnLzANBgkq
hkiG9w0BAQsFAAOCAgEA0+zvMq3kHig1ddTmmm+RibTr9/RpX7k4buanMMRqbV/y
IvP82zAHN3mvaw+cASuVsdpd0ikjhr4hnhJQLQOzOp2ccKrsdGOAgo0vddeISFAq
EWEV4lmUM3vFF796up+bSgmJ1u6RupDCMxDgF8M3eLvGuj6L0lu3zkQ0KuQLnKxL
tB0oQqn1Idg5CuuGpMvQzk29Pa3D/qHurc0EIM9SxukQuJqq63lxsYyRQFU8yMBO
hq1w5LbfaWNRrz1uklOfI/pYkAb2E2MTZrAMQkBIE2S8Jt1F8gRc96o/xOsrgvSk
a84AisX6xq1lz1Z7jGvrnXc4TMcjxZTjiTaihcYI1JIXZiLtEMSCa5l3cu8YWd6z
dLRQlqRdclVjuQfNHawRJ6GWlkK0QJosivTKwdBw3KxEtzGo8yMHERbsy57gP1UX
HOMcmZYQC0gtyR3SxfenIM/MxC3Ia2Ypab/kQ/CTnlIn2KQ5JUC6NYrGCbhFN9bp
5lKJStEwCUnLpntcrXk5XVDCNv/5RyWpRThkGOV7GetKkQ0qAY8hCzWK6oqnAhDZ
cjlYVdWfqOw3DIOX6EDNBgAqHarRVxyF9QZdOaXSyPJ0ueD2BYJEBgaCGQ8rAaU/
Qc123V5LTXDZW4CcsPBDyhy4v+c8hClAyw/IkJlfBqxB9D+/wvIMHgECZ4ptP6o=
-----END CERTIFICATE-----
# Let's Encrypt YR2
-----BEGIN CERTIFICATE-----
MIIE2jCCAsKgAwIBAgIQTr0klH4k05SALYSlL9WzGTANBgkqhkiG9w0BAQsFADAu
MQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZUjAe
Fw0yNTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYw
FAYDVQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZUjIwggEiMA0GCSqGSIb3
DQEBAQUAA4IBDwAwggEKAoIBAQDZ0LxwBppqh84luqMerV/eeL/fXQ7mLQQv1Lnp
WKZbyvGpx6wh6AfnslAnF6ewTkcHA+gSOoBvm3Dfm06AuGiF+KRut4fAcowqnAQQ
CW98+QPP/eOv/wug7Iyk4NkOxf2I6g2f55T6nJoOTLFcukeRq80JGQEYan+dPFr9
OGUgQK2hGKgNkW87pappsOAuUJcroYhRt5uUis4qaZireiseu32gzDJNBAiKtsvd
6HX4v25bpkRNcS/B/Gtc9kVbUpD+2PLPxdei3Tim55k4tfAEXwD2qyiPTxrTNq6l
N+AMr5g2c1dNqkOTwjxeV6L5lpP1rGiYvLnRaPlOqyZRPW+5AgMBAAGjge4wgesw
DgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUFBwMBMBIGA1UdEwEB/wQI
MAYBAf8CAQAwHQYDVR0OBBYEFEAVLSZ57TIgnt+ach3WMh+BDIEMMB8GA1UdIwQY
MBaAFN7nW2DQIm1AKH0/DQH+pLVStFGUMDIGCCsGAQUFBwEBBCYwJDAiBggrBgEF
BQcwAoYWaHR0cDovL3lyLmkubGVuY3Iub3JnLzATBgNVHSAEDDAKMAgGBmeBDAEC
ATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veXIuYy5sZW5jci5vcmcvMA0GCSqG
SIb3DQEBCwUAA4ICAQB0ZUQWZ9/Yn9COEpo+JfecMnB0h0vwDm/M66IqXqw3LoaL
mx9lZvRTeDIS67PUeI3yCA2W6PKRD0/FE/G57lOmS+Xy5AaaL00ICGOqjNcCaMWW
8o8nevHOd4i4lqgtznE/28QwlcdJyF8yBiWHpnyjhEpmNWJURgOCOg2xpwRMBCsj
MScqYPtOhBeuYQvSwAEeTML2Ukh6uGuX4E14q65Ja8cdjF5bAldnP1eE4FBaAwsZ
G2fOqqrKV03Y85Nw2btedP1AtliQuJZs/Jo/gXxXdc7LrH3McgnpnbTiAncX7yES
hP6kzQejllqMCIt52HOjxDGWafS7Xw+DKwqmH+Eqy8dcbOuag/1AYlQoKNVK3F5q
Hh6tEDiMqQcLIibGKteE6iHo4A/bIScbzrhXUYuism42ZYzmc48FMVIH3qy4L84E
TdAH2gtxw0PAhvRVXp8HP7wfngpzsN/8xOTpeRSbM4+Qbc56G6+Bifmv6sk1ieQb
NA3wJdl4DDUuQSV8hBgx6zoI1ZSGORprDFux7c6rhc77QZMSRrEgomBeklervEve
86ylWmZ3WWHV6RLMi8xNvjd71r4EPIGgY7BZU/VPBkq+uA7Gb6mbJnFgV43uh3xy
LRFgxIAphIukwTGSMZZR+AI+Qnp0BYTWovHXozOf3H8r6hozEoT02JHn0AeTfA==
-----END CERTIFICATE-----
# Let's Encrypt YR3
-----BEGIN CERTIFICATE-----
MIIE2jCCAsKgAwIBAgIQdv2+nJw5pmI1PsQaDsOT/jANBgkqhkiG9w0BAQsFADAu
MQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZUjAe
Fw0yNTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYw
FAYDVQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZUjMwggEiMA0GCSqGSIb3
DQEBAQUAA4IBDwAwggEKAoIBAQDJS0+QyfrZm8U0nXugJKg+3nraHoxKN9NOsGvH
T9NtcdgThWuj6gizDMqn9VQilyPJ+qKK7rjgBM/XK3ogx61EPbgQY8LiVNn4nsmR
1UFUdalb/cL/mYtXo3lu3qop7k6Ol+pOLzvlBINhl+Mq7l9VxUCM717UpYumNKxG
NRjALGg5H16C93UQlW8KgRpW58fY5Be3cLqv24bbKRFisb7S/HPA967pW6rAO/DF
FKbi35NfHKEG0jIGqxtsbYbK+/0qe2147p9oUO/SNcuaT9poLFWKmcY90UR0hXKy
+qiR6Kv7/e5gCK/BGkjLXM1AfX1CRDwOiIPPsK+RJOIj00ilAgMBAAGjge4wgesw
DgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUFBwMBMBIGA1UdEwEB/wQI
MAYBAf8CAQAwHQYDVR0OBBYEFGllKfkz+Am2QtXh87W1nR9feiJ8MB8GA1UdIwQY
MBaAFN7nW2DQIm1AKH0/DQH+pLVStFGUMDIGCCsGAQUFBwEBBCYwJDAiBggrBgEF
BQcwAoYWaHR0cDovL3lyLmkubGVuY3Iub3JnLzATBgNVHSAEDDAKMAgGBmeBDAEC
ATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veXIuYy5sZW5jci5vcmcvMA0GCSqG
SIb3DQEBCwUAA4ICAQCNj5bxci8knkGgfw3qSv0KbbjZpmKUgZzgYYW6EpiFj4Bx
8CTQ79RCEuitFdGFOvG9xfQdWArQlaO/bsmNcsz0D9wiuwxc9RCo6JC4BKRMcmKE
fRiLzHWwHZfUj0sCAY0yBryOGL80J3sD2C3mjAFwV2mVIeuVKOhQeTcstVceW97+
38AC+juHSq+xu/HuCbX0LgTzMzh8RYy8OtO80IFE2v8qAEDIK2PYoQp27nwftAIC
AtOoGzqHDJqPWeiSTQgt1ndRgGAmV7H0HssX66i8naQFlsiidol4goFYEVMVJArp
g2X5NyumCCX/aSnXKgp8leQ6XoVQz0VI6+k1a0goPUJB7xp67BkCxkwJamDOMpQL
xpdTPI2Z1TO2BuEyzBd8DC/yfm1+rvMCRG3AX44f0ra2ueiM7cdRvzcE+b3c2fun
1n/4xzigiimm8Rzs6Cc0A59mt3XhruOe+zGIXtJgn0wf9XfJhKdKcdEH5VNhFapn
Gc9Tm+fd4n5Qojd7W2CwdBUBgwYIt4Cqxqr2OEf7/k1Xm8eplMQlhwySs/hM0dY6
csOPNIXeJm1YsnJyxUGvKRWjOn+vC9k1SXilnnwhcIs9Pp9e5bckYAnB79VJXN/L
8X8xt/9Qm2xmKKe/xzKA+oRvWKofeFGKU7hcnFbyUwlCu0d+JkgWxQu4x4drcQ==
-----END CERTIFICATE-----
# ISRG Root YE (cross-signed by ISRG Root X2)
-----BEGIN CERTIFICATE-----
MIICpjCCAiugAwIBAgIRAIchZfw0tuX7qK3Vs3BftTowCgYIKoZIzj0EAwMwTzEL
MAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2VhcmNo
IEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDIwHhcNMjYwNTEzMDAwMDAwWhcN
MzIwOTAyMjM1OTU5WjAuMQswCQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4G
A1UEAxMHUm9vdCBZRTB2MBAGByqGSM49AgEGBSuBBAAiA2IABDwS/6vhrcVqcbBo
+wgdI3fwn9x7DNJJOY/lTOti0vkwuRN87RhEhTH17E7XyFjWsPYhIPt/wzOqxTd2
b+4ZJNy9ID04YywF9U5zasDVyGSNErVNtz8uSGh5izW87j77GaOB6zCB6DAOBgNV
HQ8BAf8EBAMCAQYwEwYDVR0lBAwwCgYIKwYBBQUHAwEwDwYDVR0TAQH/BAUwAwEB
/zAdBgNVHQ4EFgQUo8gmWo6hTNA1Y/ybI8g6rlbzT1YwHwYDVR0jBBgwFoAUfEKW
rt5LSDv6kviejM9ti6lyN5UwMgYIKwYBBQUHAQEEJjAkMCIGCCsGAQUFBzAChhZo
dHRwOi8veDIuaS5sZW5jci5vcmcvMBMGA1UdIAQMMAowCAYGZ4EMAQIBMCcGA1Ud
HwQgMB4wHKAaoBiGFmh0dHA6Ly94Mi5jLmxlbmNyLm9yZy8wCgYIKoZIzj0EAwMD
aQAwZgIxAMU19WCtmxVND8UHBZRoma49Z7jPs64Dma0eTu1OChVbB/2J7GV3nvYK
Ax54uk1G9QIxAO0miLVJu8PLNiXXXkiE/gsK3CTRTF/aeo4bMX42Zw40csRU6AC2
6hSW1/IWaas6dg==
-----END CERTIFICATE-----
# Let's Encrypt YE1
-----BEGIN CERTIFICATE-----
MIICizCCAhGgAwIBAgIQXd1w3TH4AchcGGp6BLgK/jAKBggqhkjOPQQDAzAuMQsw
CQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0y
NTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYD
VQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTEwdjAQBgcqhkjOPQIBBgUr
gQQAIgNiAAQHZVB1/mimla2hfSurylScjPMZaOJXLz/NnAc2sylm8WDyhU9Ccp+z
ASQi5vSwGGJjSGklkD9fdPR8GpyDIOIjCEfrnbt/v+ZSEPLLEGbaM6EccDbN7p9x
teIm2Avf+ryjge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUF
BwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFLsgykcL/tflnPmPCSqj
jDdFsbzYMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUF
BwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNV
HSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5s
ZW5jci5vcmcvMAoGCCqGSM49BAMDA2gAMGUCMQDgjUEahFT/h3DRakqiPZpLvPgf
Zwkt6K2EOMmh1nvEzl83eMLYcod4GCl3b0J1Nn0CMBNYmEQJb4CEG5WoOe7aRn/L
VKu6saHmHEynI7ysIPd8zQsK1HdmhlHKlw9Z5GpGvA==
-----END CERTIFICATE-----
# Let's Encrypt YE2
-----BEGIN CERTIFICATE-----
MIICjDCCAhGgAwIBAgIQTfOxXdbAeExQfNN7WObxFTAKBggqhkjOPQQDAzAuMQsw
CQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0y
NTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYD
VQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTIwdjAQBgcqhkjOPQIBBgUr
gQQAIgNiAARxmrQzkdbEEL3MqXt3dJQttYc47axkdDTHud5TPqM2z5uSD5cmk0Wr
HlWXvnlvqBLqiB34kluxIbmMyAiq3/YD6e80/vV259K8XQIdjFXloYOa0mIU71f7
HQ09PvYDlw+jge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUF
BwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFLlZ8o7PIvCG0zdI/3YU
GLqC2FWHMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUF
BwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNV
HSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5s
ZW5jci5vcmcvMAoGCCqGSM49BAMDA2kAMGYCMQDIcnw5dcZLN9ffynXnnkLD/itS
JEycJPb3sRkzeqBowup7vOsAwaqoCnNn/jh9wycCMQCJM6CPlaOC4pQYYbJtVPYb
DKrIb2EKk5NpOpE6/XttQYZV/3gilB9l+Cc/DOVwmyg=
-----END CERTIFICATE-----
# Let's Encrypt YE3
-----BEGIN CERTIFICATE-----
MIICizCCAhGgAwIBAgIQLTM7c3DEJq+3k6hXVBAwZzAKBggqhkjOPQQDAzAuMQsw
CQYDVQQGEwJVUzENMAsGA1UEChMESVNSRzEQMA4GA1UEAxMHUm9vdCBZRTAeFw0y
NTA5MDMwMDAwMDBaFw0yODA5MDIyMzU5NTlaMDMxCzAJBgNVBAYTAlVTMRYwFAYD
VQQKEw1MZXQncyBFbmNyeXB0MQwwCgYDVQQDEwNZRTMwdjAQBgcqhkjOPQIBBgUr
gQQAIgNiAAS7HaCvDM9Y3aYPW+iH6uUTK2KFUYx0vye5xK1KNTWZUgloiW2budqz
vCQaarmJTNujiV+ZrWrOpox+N4kTsiCec6yfw7VGmErLC5ZSq2X4d2vJc1g8VIU3
fb7CuzJ/bDOjge4wgeswDgYDVR0PAQH/BAQDAgGGMBMGA1UdJQQMMAoGCCsGAQUF
BwMBMBIGA1UdEwEB/wQIMAYBAf8CAQAwHQYDVR0OBBYEFPaiftZeI2/d3UVGYR6C
FXXN8eaOMB8GA1UdIwQYMBaAFKPIJlqOoUzQNWP8myPIOq5W809WMDIGCCsGAQUF
BwEBBCYwJDAiBggrBgEFBQcwAoYWaHR0cDovL3llLmkubGVuY3Iub3JnLzATBgNV
HSAEDDAKMAgGBmeBDAECATAnBgNVHR8EIDAeMBygGqAYhhZodHRwOi8veWUuYy5s
ZW5jci5vcmcvMAoGCCqGSM49BAMDA2gAMGUCMHD5+4lU6i9k7inE4Opkebs+IFjY
jlD9BNaPyQe9/hBSjOOTaF5UZzlNy64JID6VUwIxANr7lTvWWzlGU1PpCR7lfDVX
tmGgr3dPHkigUXaTWbbLrx84pOAdd3FEGJM2Kf5etA==
-----END CERTIFICATE-----
"""


class IntermediateChainAdapter(HTTPAdapter):
    """Supplies official Let's Encrypt Gen-Y intermediates alongside trusted roots without disabling TLS verification."""

    def _ssl_context(self):
        ctx = ssl.create_default_context(cafile=requests.certs.where())
        ctx.load_verify_locations(cadata=LETS_ENCRYPT_GEN_Y_INTERMEDIATES)
        return ctx

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = self._ssl_context()
        return super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, *args, **kwargs):
        kwargs["ssl_context"] = self._ssl_context()
        return super().proxy_manager_for(*args, **kwargs)

    def cert_verify(self, conn, url, verify, cert):
        super().cert_verify(conn, url, verify, cert)
        if verify is True:
            conn.ca_certs = None


def utf8_prefix(value, size):
    return str(value).encode("utf-8")[:size].decode("utf-8", errors="ignore")


def identifier(value, name):
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value.encode("utf-8")) > 512
            or any(unicodedata.category(c) == "Cc" for c in value)):
        raise ValueError(name + " must be a 1-512 byte identifier")
    return value


def http_url(value):
    if not isinstance(value, str) or len(value.encode("utf-8")) > 8192:
        raise ValueError("Invalid HTTP(S) URL")
    parsed = urlparse(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or any(c.isspace() or unicodedata.category(c) == "Cc" for c in value)):
        raise ValueError("Invalid HTTP(S) URL")
    parsed.port
    return value


def protocol_headers(headers):
    if not isinstance(headers, dict) or len(headers) > 64:
        raise ValueError("headers must be an object with at most 64 entries")
    for name, value in headers.items():
        if (not isinstance(name, str) or len(name.encode("utf-8")) > 256
                or not re.fullmatch(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+", name)
                or not isinstance(value, str) or len(value.encode("utf-8")) > 8192
                or any(c in value for c in "\r\n\0")):
            raise ValueError("Invalid HTTP header")
    return headers


class SourceError(Exception):
    def __init__(self, scope, code, message, retryable=False, retry_after=None):
        super().__init__(message)
        self.fields = dict(scope=scope, code=code,
                           message=utf8_prefix(message, 8192) or "Request failed",
                           retryable=bool(retryable))
        if retry_after is not None:
            self.fields["retry_after_seconds"] = max(0, min(86400, int(retry_after)))


class CommandDeadline:
    def __init__(self, deadline_at, scope):
        deadline = datetime.datetime.fromisoformat(deadline_at.replace("Z", "+00:00"))
        if deadline.tzinfo is None or deadline.utcoffset() is None:
            raise ValueError("deadline_at must include a timezone")
        seconds = (deadline - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        self.expires_at = time.monotonic() + seconds - 0.05
        self.scope = scope
        self.cancelled = threading.Event()

    def remaining(self):
        value = self.expires_at - time.monotonic()
        if self.cancelled.is_set() or value <= 0:
            raise SourceError(self.scope, "source_unavailable", "Command deadline reached", True)
        return value


def run_before_deadline(operation, deadline, *args):
    # A socket read timeout alone does not bound slow, continuously streaming responses.
    outcomes = queue.Queue(maxsize=1)

    def execute():
        try:
            outcomes.put((operation(*args, deadline), None))
        except Exception as error:
            outcomes.put((None, error))

    deadline.remaining()
    threading.Thread(target=execute, daemon=True).start()
    try:
        result, error = outcomes.get(timeout=deadline.remaining())
    except queue.Empty:
        deadline.cancelled.set()
        raise SourceError(deadline.scope, "source_unavailable", "Command deadline reached", True)
    deadline.remaining()
    if error is not None:
        raise error
    return result


def retry_after(value):
    if not value:
        return None
    try:
        return max(0, min(86400, int(value)))
    except (ValueError, TypeError):
        try:
            when = parsedate_to_datetime(value)
            return max(0, min(86400, int((when - datetime.datetime.now(datetime.timezone.utc)).total_seconds())))
        except (ValueError, TypeError, OverflowError):
            return None


def duration_seconds(text):
    text = str(text or "").strip()
    if re.fullmatch(r"\d+(?::\d{1,2}){1,2}", text):
        total = 0
        for part in text.split(":"):
            total = total * 60 + int(part)
        return total if total <= 604800 else None
    match = re.fullmatch(r"P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", text)
    if match:
        d, h, m, s = match.groups()
        total = int(float(d or 0) * 86400 + float(h or 0) * 3600 + float(m or 0) * 60 + float(s or 0))
        return total if total <= 604800 else None
    h = re.search(r"(\d+)\s*小时", text)
    m = re.search(r"(\d+)\s*分钟", text)
    s = re.search(r"(\d+)\s*秒", text)
    if h or m or s:
        total = (int(h[1]) * 3600 if h else 0) + (int(m[1]) * 60 if m else 0) + (int(s[1]) if s else 0)
        return total if total <= 604800 else None
    return int(text) if text.isdigit() and int(text) <= 604800 else None


def meta_value(soup, name):
    node = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"itemprop": re.compile("^" + re.escape(name) + "$", re.I)})
    return node.get("content", "").strip() if node else ""


def page_metadata(soup):
    title = meta_value(soup, "og:title")
    if not title:
        node = soup.select_one("h1") or soup.select_one("title")
        title = node.get_text(" ", strip=True) if node else ""
    return dict(title=title, thumbnail_url=meta_value(soup, "og:image"),
                duration_seconds=duration_seconds(meta_value(soup, "video:duration") or meta_value(soup, "duration")))


def image_url(node, base):
    if node is None:
        return ""
    for key in ("data-original", "data-lazy-src", "data-src", "src"):
        value = node.get(key, "").strip()
        if value and not value.startswith("data:"):
            return urljoin(base, value)
    return ""


class BaseCrawler:
    @staticmethod
    def _new_session():
        session = requests.Session()  # requests' default adapter performs no automatic retries.
        session.mount("https://", IntermediateChainAdapter())
        return session

    def __init__(self, job):
        self.feed_id = job["feed_id"]
        self.config = job.get("config", {})
        self.base_url = http_url(self.config.get("base_url", DEFAULT_BASE_URL)).rstrip("/")
        self.custom_headers = protocol_headers(self.config.get("headers", {}))
        self.session = self._new_session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
        self.session.headers.update(self.custom_headers)
        proxy = job.get("network", {}).get("proxy_url")
        if proxy:
            self.session.proxies.update({"http": proxy, "https": proxy})
        self.pages = {}
        self.metadata = {}
        self.state_lock = threading.Lock()

    def fetch_text(self, url, deadline, scope, referer=None, method="GET", headers=None):
        # Expired operations keep their own Session and cannot commit late cookies or cache entries.
        with self._new_session() as session:
            with self.state_lock:
                deadline.remaining()
                session.headers.update(self.session.headers)
                session.cookies.update(self.session.cookies)
                session.proxies.update(self.session.proxies)
                session.trust_env = self.session.trust_env
            request_headers = dict(headers or {})
            if referer:
                request_headers["Referer"] = referer
            for _ in range(11):
                deadline.remaining()
                try:
                    with session.request(method, http_url(url), headers=request_headers,
                                         data=b"" if method == "POST" else None,
                                         timeout=Timeout(total=min(30, deadline.remaining())),
                                         stream=True, allow_redirects=False) as response:
                        deadline.remaining()
                        status = response.status_code
                        if status in {301, 302, 303, 307, 308}:
                            location = response.headers.get("Location")
                            if not location:
                                raise SourceError(scope, "parse_failed", "Redirect has no Location header")
                            url = http_url(urljoin(url, location))
                            if status == 303 or (status in {301, 302} and method == "POST"):
                                method = "GET"
                            continue
                        if status >= 400:
                            code = {401: "auth_required", 403: "auth_required", 404: "not_found",
                                    410: "not_found", 429: "rate_limited"}.get(status, "source_unavailable")
                            error_scope = "source" if code in {"auth_required", "rate_limited"} else scope
                            raise SourceError(error_scope, code, "Source returned HTTP %d" % status,
                                              code in {"rate_limited", "source_unavailable"},
                                              retry_after(response.headers.get("Retry-After"))
                                              if code in {"rate_limited", "source_unavailable"} else None)
                        chunks, size = [], 0
                        for chunk in response.iter_content(chunk_size=65536):
                            deadline.remaining()
                            size += len(chunk)
                            if size > 8 * 1024 * 1024:
                                raise SourceError(scope, "parse_failed", "Source response exceeds 8 MiB")
                            chunks.append(chunk)
                        text = b"".join(chunks).decode("utf-8", errors="replace")
                        if ("cf-chl-" in text and "challenge-platform" in text) or ("Just a moment" in text and len(text) < 8000):
                            raise SourceError("source", "auth_required", "Source requires browser verification or a valid Cookie")
                        with self.state_lock:
                            deadline.remaining()
                            self.session.cookies.update(session.cookies)
                        return text
                except requests.exceptions.RequestException as error:
                    raise SourceError(scope, "source_unavailable", "Source network request failed", True) from error
            raise SourceError(scope, "source_unavailable", "Too many source redirects", True)

    def next_page(self, soup, page):
        base = soup.find("base", href=True)
        reference = urljoin(self.page_url(page), base["href"]) if base else self.page_url(page)
        for link in soup.select("a[href]"):
            if link.get("aria-disabled") == "true" or "disabled" in link.get("class", []):
                continue
            address = urlparse(urljoin(reference, link["href"]))
            if address.hostname != urlparse(self.base_url).hostname:
                continue
            number = self.page_number(address)
            if number is not None and number > page:
                return page + 1
        return None

    def discover(self, cursor, limit, deadline):
        deadline.remaining()
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        if cursor is None:
            page, offset = 1, 0
        else:
            identifier(cursor, "cursor")
            match = re.fullmatch(r"page:([1-9][0-9]*):(0|[1-9][0-9]*)", cursor)
            if not match:
                raise ValueError("Invalid pagination cursor")
            page, offset = map(int, match.groups())
        if page not in self.pages:
            text = self.fetch_text(self.page_url(page), deadline, "source", self.base_url + "/")
            soup = BeautifulSoup(text, "html.parser")
            rows = self.parse_listing(soup)
            if not rows and not (soup.select_one(".no-results, .no-videos, .empty-list")
                                 or re.search(r"no (?:videos|results|items)|暂无视频|没有视频", soup.get_text(), re.I)):
                raise SourceError("source", "parse_failed", "Unrecognized video list structure")
            previous = {key for number, cached in self.pages.items() if number < page for key in cached["keys"]}
            items, keys = [], set()
            for row in rows:
                source_id = identifier(str(row["id"]), "source_id")
                key = identifier("detail:" + source_id, "discovery_key")
                if key in keys:
                    continue
                keys.add(key)
                if key not in previous:
                    items.append(dict(discovery_key=key, source_id=source_id,
                                      locator=dict(id=source_id, detail_url=http_url(row["detail_url"]))))
            following = self.next_page(soup, page)
            with self.state_lock:
                deadline.remaining()
                self.pages[page] = dict(items=items, keys=keys, next_page=following)
                for row in rows:
                    self.metadata.setdefault(str(row["id"]), row)
        cached = self.pages[page]
        if offset > len(cached["items"]):
            raise ValueError("Cursor offset is outside the page")
        selected = cached["items"][offset:offset + limit]
        end = offset + len(selected)
        following = ("page:%d:%d" % (page, end) if end < len(cached["items"])
                     else "page:%d:0" % cached["next_page"] if cached["next_page"] is not None else None)
        deadline.remaining()
        return dict(items=selected, next_cursor=following)

    def media_object(self, url, referer):
        url = http_url(url)
        headers = {"User-Agent": self.session.headers["User-Agent"]}
        if referer:
            headers["Referer"] = referer
        headers.update(self.custom_headers)
        with self.state_lock:
            prepared = self.session.prepare_request(requests.Request("GET", url, headers=headers))
        if prepared.headers.get("Cookie"):
            headers["Cookie"] = prepared.headers["Cookie"]
        return dict(type="url", url=url, headers=protocol_headers(headers))

    def resolve(self, candidate, deadline):
        deadline.remaining()
        key = identifier(candidate["discovery_key"], "discovery_key")
        locator = candidate["locator"]
        if not isinstance(locator, dict) or len(json.dumps(locator, ensure_ascii=False).encode("utf-8")) > 16384:
            raise ValueError("locator must be an object of at most 16 KiB")
        source_id = identifier(candidate.get("source_id", locator["id"]), "source_id")
        if source_id != identifier(locator["id"], "locator.id"):
            raise ValueError("Candidate source_id does not match locator.id")
        detail = http_url(locator["detail_url"])
        data = self.resolve_detail(source_id, detail, deadline)
        row = self.metadata.get(source_id, {})
        title = utf8_prefix(str(data.get("title") or row.get("title") or "").strip(), 4096)
        if not title or not data.get("media_url"):
            raise SourceError("item", "parse_failed", "Missing video title or playable media URL")
        result = dict(discovery_key=key, source_id=source_id, title=title, detail_url=detail,
                      media=self.media_object(urljoin(detail, data["media_url"]), data.get("media_referer", detail)))
        thumbnail = data.get("thumbnail_url") or row.get("thumbnail_url")
        if thumbnail:
            result["thumbnail"] = self.media_object(urljoin(detail, thumbnail), data.get("thumbnail_referer", detail))
        for field, size in (("author", 1024), ("description", 65536)):
            value = str(data.get(field) or row.get(field) or "").strip()
            if value:
                result[field] = utf8_prefix(value, size)
        duration = data.get("duration_seconds")
        if duration is None:
            duration = row.get("duration_seconds")
        if type(duration) is int and 0 <= duration <= 604800:
            result["duration_seconds"] = duration
        # Site tags cannot create project tags. Only explicitly supplied existing names are eligible.
        existing = self.config.get("existing_tags", [])
        if isinstance(existing, list):
            tags = list(dict.fromkeys(t for t in data.get("tags", []) if isinstance(t, str)
                                     and t.strip() and t in existing and len(t.encode("utf-8")) <= 256))[:100]
            if tags:
                result["tags"] = tags
        deadline.remaining()
        return result


def unique_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("Duplicate JSON key: " + key)
        value[key] = item
    return value


def load_json(text):
    def reject_constant(value):
        raise ValueError("Invalid JSON constant: " + value)
    value = json.loads(text, object_pairs_hook=unique_keys, parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("JSON must be an object")
    return value


class ProtocolWriter:
    def __init__(self):
        self.total_bytes = 0

    def write(self, response):
        line = json.dumps(response, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        size = len(line.encode("utf-8"))
        if size > 1024 * 1024 or self.total_bytes + size > 64 * 1024 * 1024:
            raise ValueError("Protocol output size limit reached")
        sys.stdout.write(line)
        sys.stdout.flush()
        self.total_bytes += size


def main():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=CRAWLER_NAME + " crawler.v3")
    parser.add_argument("--job", required=True)
    args = parser.parse_args()
    with open(args.job, encoding="utf-8") as file:
        job = load_json(file.read())
    if job.get("protocol") != CRAWLER_PROTOCOL:
        raise ValueError("Unsupported protocol")
    if job.get("feed_id") not in {f["id"] for f in json.loads(CRAWLER_FEEDS)}:
        raise ValueError("Unsupported feed_id")
    for field in ("task_id", "crawler_id"):
        if not isinstance(job.get(field), str) or not job[field].strip():
            raise ValueError(field + " must be a nonempty string")
    if not isinstance(job.get("work_dir"), str) or not os.path.isabs(job["work_dir"]):
        raise ValueError("work_dir must be an absolute path")
    for field in ("config", "network"):
        job.setdefault(field, {})
        if not isinstance(job[field], dict):
            raise ValueError(field + " must be an object")
    proxy = job["network"].get("proxy_url")
    if proxy is not None and (not isinstance(proxy, str) or not proxy.strip()):
        raise ValueError("network.proxy_url must be a nonempty string")
    if proxy:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            os.environ[name] = proxy
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = ""
    crawler = Crawler(job)
    writer = ProtocolWriter()
    try:
        while True:
            line = sys.stdin.readline(1024 * 1024 + 1)
            if not line:
                raise EOFError("stdin closed before stop")
            if len(line.encode("utf-8")) > 1024 * 1024:
                raise ValueError("Command exceeds 1 MiB")
            command = load_json(line)
            request_id = identifier(command.get("request_id"), "request_id")
            kind = command.get("type")
            response = dict(request_id=request_id)
            if kind == "stop":
                writer.write(dict(type="stopped", **response))
                return
            scope = "source" if kind == "discover" else "item"
            deadline = None
            try:
                deadline = CommandDeadline(command["deadline_at"], scope)
                if kind == "discover":
                    fields = run_before_deadline(crawler.discover, deadline, command["cursor"], command["limit"])
                    response.update(type="page", **fields)
                elif kind == "resolve":
                    fields = run_before_deadline(crawler.resolve, deadline, command["candidate"])
                    response.update(type="item", **fields)
                else:
                    raise ValueError("Unknown command type")
            except SourceError as error:
                response.update(type="error", **error.fields)
            except Exception as error:
                traceback.print_exc(file=sys.stderr)
                response.update(type="error", scope=scope, code="parse_failed",
                                message=utf8_prefix(error, 8192) or "Parse failed", retryable=False)
            finally:
                if deadline is not None:
                    deadline.cancelled.set()
            writer.write(response)
    finally:
        crawler.session.close()

def _kvs_get_license_token(license_code):
    license_code = license_code.replace("$", "")
    license_values = [int(c) for c in license_code]
    modlicense = license_code.replace("0", "1")
    center = len(modlicense) // 2
    fronthalf = int(modlicense[:center + 1])
    backhalf = int(modlicense[center:])
    modlicense = str(4 * abs(fronthalf - backhalf))[:center + 1]
    return [
        (license_values[index + offset] + current) % 10
        for index, current in enumerate(int(c) for c in modlicense)
        for offset in range(4)
    ]

def _kvs_get_real_url(video_url, license_code):
    if not video_url.startswith("function/0/"):
        return video_url
    parsed = urlparse(video_url[len("function/0/"):])
    license_token = _kvs_get_license_token(license_code)
    urlparts = parsed.path.split("/")
    hash_length = 32
    hash_ = urlparts[3][:hash_length]
    indices = list(range(hash_length))
    accum = 0
    for src in reversed(range(hash_length)):
        accum += license_token[src]
        dest = (src + accum) % hash_length
        indices[src], indices[dest] = indices[dest], indices[src]
    urlparts[3] = "".join(hash_[idx] for idx in indices) + urlparts[3][hash_length:]
    return parsed._replace(path="/".join(urlparts)).geturl()


def kvs_media(text):
    match = re.search(r"\bflashvars\s*=\s*(\{.*?\})\s*;", text, re.S)
    if not match:
        # Some KVS sites randomize the player configuration variable on every response.
        match = next((m for m in re.finditer(r"\b(?:var|let|const)\s+[\w$]+\s*=\s*(\{.*?\})\s*;", text, re.S)
                      if re.search(r"\bvideo_url\s*:", m[1])), None)
    if not match:
        return {}
    fields = dict(re.findall(r"\b(\w+)\s*:\s*'((?:\\.|[^'\\])*)'", match[1]))
    fields.update(dict(re.findall(r'\b(\w+)\s*:\s*"((?:\\.|[^"\\])*)"', match[1])))
    candidates = []
    for name, value in fields.items():
        if not re.fullmatch(r"video_(?:alt_)?url\d*", name) or not value:
            continue
        value = html.unescape(value.replace("\\/", "/"))
        if value.startswith("function/0/"):
            if not fields.get("license_code"):
                continue
            value = _kvs_get_real_url(value, fields["license_code"])
        label = fields.get(name + "_text", "")
        quality = re.search(r"(\d{3,4})p", label + " " + value)
        if value.startswith(("http://", "https://", "//", "/")):
            candidates.append((int(quality[1]) if quality else 0, value))
    result = page_metadata(BeautifulSoup(text, "html.parser"))
    if candidates:
        result["media_url"] = max(candidates, key=lambda pair: pair[0])[1]
    if fields.get("preview_url"):
        result["thumbnail_url"] = fields["preview_url"]
    return result


DEFAULT_BASE_URL = "https://baddiesonly.tv"
FEED_PATHS = {"latest": "latest-updates", "hot": "most-popular", "top": "top-rated"}


class Crawler(BaseCrawler):
    def page_url(self, page):
        return self.base_url + "/" + FEED_PATHS[self.feed_id] + "/" + (str(page) + "/" if page > 1 else "")

    def page_number(self, address):
        match = re.fullmatch("/" + FEED_PATHS[self.feed_id] + r"/(\d+)/?", address.path)
        return int(match[1]) if match else None

    def parse_listing(self, soup):
        rows = []
        base_host = urlparse(self.base_url).hostname
        for card in soup.select("div.item"):
            link = card.find("a", href=re.compile(r"/videos/\d+/"))
            if not link:
                continue
            detail_url = urljoin(self.base_url, link["href"])
            if urlparse(detail_url).hostname != base_host:
                continue
            source_id = re.search(r"/videos/(\d+)/", link["href"])[1]
            image = card.find("img")
            title = card.select_one(".title")
            duration = card.select_one(".duration-time, .duration")
            rows.append(dict(id=source_id, detail_url=detail_url,
                             title=link.get("title") or (title.get_text(" ", strip=True) if title else image.get("alt", "") if image else ""),
                             thumbnail_url=image_url(image, self.base_url),
                             duration_seconds=duration_seconds(duration.get_text(strip=True)) if duration else None))
        return rows

    @staticmethod
    def normalize_thumbnail_url(url):
        """baddiesonly.tv omits Let's Encrypt Gen-Y intermediates; its screenshot path is served directly over HTTP."""
        if not url:
            return url
        parsed = urlparse(url)
        if parsed.scheme == "https" and (parsed.hostname or "").lower() == "baddiesonly.tv":
            return parsed._replace(scheme="http").geturl()
        return url

    def resolve_media_redirect(self, media_url, deadline, referer):
        """Resolve origin /get_file/ 302 redirects to direct CDN URLs so downstream downloaders use complete TLS chains."""
        current = http_url(media_url)
        base_host = urlparse(self.base_url).hostname
        if not base_host or urlparse(current).hostname != base_host:
            return current
        with self._new_session() as session:
            with self.state_lock:
                deadline.remaining()
                session.headers.update(self.session.headers)
                session.cookies.update(self.session.cookies)
                session.proxies.update(self.session.proxies)
                session.trust_env = self.session.trust_env
            headers = {"Range": "bytes=0-0"}
            if referer:
                headers["Referer"] = referer
            for _ in range(5):
                deadline.remaining()
                try:
                    with session.get(current, headers=headers,
                                     timeout=Timeout(total=min(30, deadline.remaining())),
                                     stream=True, allow_redirects=False) as response:
                        deadline.remaining()
                        status = response.status_code
                        if status in {301, 302, 303, 307, 308}:
                            location = response.headers.get("Location")
                            if not location:
                                raise SourceError("item", "parse_failed", "Media redirect has no Location header")
                            nxt = http_url(urljoin(current, location))
                            current = nxt
                            if urlparse(current).hostname != base_host:
                                return current
                            continue
                        if status >= 400:
                            code = {401: "auth_required", 403: "auth_required", 404: "not_found",
                                    410: "not_found", 429: "rate_limited"}.get(status, "source_unavailable")
                            error_scope = "source" if code in {"auth_required", "rate_limited"} else "item"
                            raise SourceError(error_scope, code, "Media redirect returned HTTP %d" % status,
                                              code in {"rate_limited", "source_unavailable"},
                                              retry_after(response.headers.get("Retry-After"))
                                              if code in {"rate_limited", "source_unavailable"} else None)
                        return current
                except requests.exceptions.RequestException as error:
                    raise SourceError("item", "source_unavailable", "Media redirect network request failed", True) from error
            raise SourceError("item", "source_unavailable", "Too many media redirects", True)

    def resolve_detail(self, source_id, detail, deadline):
        text = self.fetch_text(detail, deadline, "item", self.base_url + "/")
        result = kvs_media(text)
        if result.get("title"):
            result["title"] = re.sub(r"\s*[-|]\s*BaddiesOnly\.tv.*$", "", result["title"], flags=re.I).strip()
        if result.get("media_url"):
            abs_media = urljoin(detail, result["media_url"])
            result["media_url"] = self.resolve_media_redirect(abs_media, deadline, detail)
        thumb = result.get("thumbnail_url") or self.metadata.get(source_id, {}).get("thumbnail_url")
        if thumb:
            result["thumbnail_url"] = self.normalize_thumbnail_url(urljoin(detail, thumb))
        soup = BeautifulSoup(text, "html.parser")
        tags = [a.get_text(" ", strip=True) for a in soup.select('a[href*="/tags/"], a[href*="/categories/"]') if a.get_text(strip=True)]
        if tags:
            result["tags"] = tags
        return result


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        os._exit(0)
