#!/bin/bash

# Script de prueba para verificar State Delta
# Uso: ./test_state_delta.sh

set -e

BASE_URL="http://localhost:8080"
SESSION_ID="state-delta-test-$(date +%s)"

echo "========================================="
echo "Test de State Delta"
echo "========================================="
echo ""
echo "Session ID: $SESSION_ID"
echo "Base URL: $BASE_URL"
echo ""

# Color codes
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Test 1: Enviar primer mensaje
echo -e "${BLUE}[1/4] Enviando primer mensaje...${NC}"
curl -s -X POST "$BASE_URL/api/llm/call?session_id=$SESSION_ID" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Hola, mi nombre es Carlos"}' | head -20

echo -e "\n${GREEN}✓ Primer mensaje enviado${NC}\n"
sleep 2

# Test 2: Verificar estado de la sesión
echo -e "${BLUE}[2/4] Verificando estado de la sesión...${NC}"
STATE_RESPONSE=$(curl -s "$BASE_URL/api/llm/session/state/$SESSION_ID")
echo "$STATE_RESPONSE" | python3 -m json.tool

# Verificar que state_delta se guardó
if echo "$STATE_RESPONSE" | grep -q "user_language"; then
    echo -e "\n${GREEN}✓ State delta encontrado: user_language${NC}"
else
    echo -e "\n${YELLOW}⚠ State delta no encontrado en el estado${NC}"
fi

if echo "$STATE_RESPONSE" | grep -q "user_timezone"; then
    echo -e "${GREEN}✓ State delta encontrado: user_timezone${NC}"
else
    echo -e "${YELLOW}⚠ State delta no encontrado en el estado${NC}"
fi

if echo "$STATE_RESPONSE" | grep -q "message_count"; then
    echo -e "${GREEN}✓ State delta encontrado: message_count${NC}"
else
    echo -e "${YELLOW}⚠ State delta no encontrado en el estado${NC}"
fi

echo ""
sleep 2

# Test 3: Enviar segundo mensaje
echo -e "${BLUE}[3/4] Enviando segundo mensaje...${NC}"
curl -s -X POST "$BASE_URL/api/llm/call?session_id=$SESSION_ID" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "¿Cuál es mi nombre?"}' | head -20

echo -e "\n${GREEN}✓ Segundo mensaje enviado${NC}\n"
sleep 2

# Test 4: Verificar estado actualizado
echo -e "${BLUE}[4/4] Verificando estado actualizado...${NC}"
STATE_RESPONSE_2=$(curl -s "$BASE_URL/api/llm/session/state/$SESSION_ID")
echo "$STATE_RESPONSE_2" | python3 -m json.tool

# Extraer message_count
MESSAGE_COUNT=$(echo "$STATE_RESPONSE_2" | python3 -c "import sys, json; print(json.load(sys.stdin)['state'].get('message_count', 0))" 2>/dev/null || echo "0")

if [ "$MESSAGE_COUNT" -gt "1" ]; then
    echo -e "\n${GREEN}✓ Message count incrementado: $MESSAGE_COUNT${NC}"
else
    echo -e "\n${YELLOW}⚠ Message count no incrementado (esperado > 1, actual: $MESSAGE_COUNT)${NC}"
fi

echo ""
echo "========================================="
echo -e "${GREEN}Test completado${NC}"
echo "========================================="
echo ""
echo "Para ver los logs del servidor, ejecuta:"
echo "  tail -f /var/log/app.log"
echo ""
echo "Para limpiar la sesión de prueba:"
echo "  curl -X POST $BASE_URL/api/llm/reset?session_id=$SESSION_ID"
echo ""
