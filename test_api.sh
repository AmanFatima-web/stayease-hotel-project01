#!/bin/bash
# StayEase API self-test. Usage:  ./test_api.sh [BASE_URL]
# Optional admin check: ADMIN_USER=admin ADMIN_PASS=xxx ./test_api.sh
BASE=${1:-http://192.168.75.20:8000}
API="$BASE/api/v1"
U="tester$RANDOM"; P="TestPass123"; P2="NewPass456"
HDR=$(mktemp); pass=0; failn=0

check() {  # name expected actual
  if [ "$2" = "$3" ]; then echo "PASS  $1 ($3)"; pass=$((pass+1))
  else echo "FAIL  $1 (expected $2, got $3)"; failn=$((failn+1)); fi
}
code() { curl -s -o /dev/null -w "%{http_code}" "$@"; }
J="Content-Type: application/json"
RES='{"guest_name":"Zara Chaudhry","contact":"0300-1234567","room_category":"Deluxe Double Room","check_in_date":"2026-12-05","nights":3,"total_bill":1}'

echo "== Testing $API as user $U =="
check "health returns 200"            200 "$(code $API/health)"
curl -s $API/health | grep -Eq '"db_reachable": *true' && r=yes || r=no
check "health db_reachable is true"   yes "$r"
check "bad Host header rejected"      400 "$(code -H 'Host: evil.com' $API/health)"
check "me without login"              401 "$(code $API/auth/me)"
check "reservations without login"    401 "$(code $API/reservations)"
check "register new user"             201 "$(code -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"$P\"}" $API/auth/register)"
check "register duplicate"            400 "$(code -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"$P\"}" $API/auth/register)"
check "register short password"       400 "$(code -X POST -H "$J" -d '{"username":"abcde","password":"123"}' $API/auth/register)"
check "login wrong password"          401 "$(code -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"wrong\"}" $API/auth/login)"
check "login correct"                 200 "$(curl -s -D $HDR -o /dev/null -w '%{http_code}' -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"$P\"}" $API/auth/login)"

SC=$(grep -i '^set-cookie' $HDR | tr -d '\r')
for flag in HttpOnly SameSite; do
  echo "$SC" | grep -qi "$flag" && r=yes || r=no
  check "cookie has $flag" yes "$r"
done
TOKEN=$(echo "$SC" | sed -E 's/.*access_token=([^;]*);.*/\1/')
C="Cookie: access_token=$TOKEN"

check "me with cookie"                200 "$(code -H "$C" $API/auth/me)"
check "create reservation"            201 "$(code -X POST -H "$J" -H "$C" -d "$RES" $API/reservations)"
ID2=$(curl -s -X POST -H "$J" -H "$C" -d "$RES" $API/reservations | grep -o '"id": *[0-9]*' | head -1 | grep -o '[0-9]*$')
check "create invalid (nights=0)"     400 "$(code -X POST -H "$J" -H "$C" -d "${RES/\"nights\":3/\"nights\":0}" $API/reservations)"
check "create invalid room"           400 "$(code -X POST -H "$J" -H "$C" -d "${RES/Deluxe Double Room/Fake Room}" $API/reservations)"
check "list reservations"             200 "$(code -H "$C" $API/reservations)"
curl -s -H "$C" $API/reservations | grep -q '0300-1234567' && r=yes || r=no
check "contact returned decrypted"    yes "$r"
curl -s -H "$C" $API/reservations | grep -q '"total_bill": *28500' && r=yes || r=no
check "total_bill recalculated (9500x3)" yes "$r"
check "update reservation"            200 "$(code -X PUT -H "$J" -H "$C" -d "$RES" $API/reservations/$ID2)"
check "reservation not found"         404 "$(code -H "$C" $API/reservations/999999)"
check "admin route as normal user"    403 "$(code -H "$C" $API/admin/users)"
check "admin route without login"     401 "$(code $API/admin/users)"
check "change-password wrong current" 400 "$(code -X POST -H "$J" -H "$C" -d '{"current_password":"bad","new_password":"NewPass456"}' $API/auth/change-password)"
check "change-password ok"            200 "$(code -X POST -H "$J" -H "$C" -d "{\"current_password\":\"$P\",\"new_password\":\"$P2\"}" $API/auth/change-password)"
check "login with old password"       401 "$(code -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"$P\"}" $API/auth/login)"
check "login with new password"       200 "$(code -X POST -H "$J" -d "{\"username\":\"$U\",\"password\":\"$P2\"}" $API/auth/login)"
check "delete reservation"            200 "$(code -X DELETE -H "$C" $API/reservations/$ID2)"
check "delete again"                  404 "$(code -X DELETE -H "$C" $API/reservations/$ID2)"
check "tampered token rejected"       401 "$(code -H "Cookie: access_token=${TOKEN}x" $API/auth/me)"
check "logout"                        200 "$(code -X POST $API/auth/logout)"

if [ -n "$ADMIN_USER" ]; then
  curl -s -D $HDR -o /dev/null -X POST -H "$J" -d "{\"username\":\"$ADMIN_USER\",\"password\":\"$ADMIN_PASS\"}" $API/auth/login
  AT=$(grep -i '^set-cookie' $HDR | tr -d '\r' | sed -E 's/.*access_token=([^;]*);.*/\1/')
  check "admin route as admin"        200 "$(code -H "Cookie: access_token=$AT" $API/admin/users)"
fi

echo "== Result: $pass passed, $failn failed =="
echo "(429 comes from Nginx on VM1; 500 is not triggered on purpose.)"
rm -f $HDR
[ $failn -eq 0 ]
