"""
Сканер QR-коду версії 1 (21 x 21) — "сферичний кінь у вакуумі".

Вхід: матриця 21x21 з 0 і 1 (1 = чорний модуль), як у тесті викладача.
Вихід: закодований текст.

Умови (видно з тестової матриці "Warrior"):
  * версія 1, рівень корекції H, маска 0  ->  (рядок + стовпець) % 2 == 0;
  * байтовий режим: 4 біти режиму 0100, 8 бітів довжини, далі байти тексту;
  * байти корекції помилок не читаємо — вважаємо, що камера все розпізнала ідеально.

Запуск тестів: python qr.py
"""
SIZE = 21


# ---------------------------------------------------------------------------
# 1. Де лежать службові модулі (їх при читанні даних пропускаємо)
# ---------------------------------------------------------------------------
def is_function_module(r, c):
    if r <= 8 and c <= 8:                 # шукач зліва зверху + формат
        return True
    if r <= 8 and c >= SIZE - 8:          # шукач справа зверху + формат
        return True
    if r >= SIZE - 8 and c <= 8:          # шукач зліва знизу + формат + темний модуль
        return True
    return r == 6 or c == 6               # лінії синхронізації


# ---------------------------------------------------------------------------
# 2. Порядок читання даних "змійкою"
#    Починаємо з правого нижнього кута, йдемо парами стовпців (правий, лівий),
#    вгору, потім вниз, і так далі наліво. Стовпець 6 пропускаємо.
# ---------------------------------------------------------------------------
def data_positions():
    positions = []
    upward = True
    right = SIZE - 1
    while right > 0:
        if right == 6:                    # стовпець синхронізації
            right -= 1
        rows = range(SIZE - 1, -1, -1) if upward else range(SIZE)
        for r in rows:
            for c in (right, right - 1):
                if not is_function_module(r, c):
                    positions.append((r, c))
        upward = not upward
        right -= 2
    return positions


def mask0(r, c):
    return (r + c) % 2 == 0


# ---------------------------------------------------------------------------
# 3. Сканер
# ---------------------------------------------------------------------------
def scanner(qrcode):
    # читаємо біти змійкою і знімаємо маску 0 (інвертуємо модулі, де (r+c) парне)
    bits = "".join(
        str(qrcode[r][c] ^ mask0(r, c))
        for r, c in data_positions()
    )
    mode = bits[0:4]
    if mode != "0100":
        raise ValueError(f"Очікується байтовий режим 0100, а тут {mode}")
    length = int(bits[4:12], 2)
    data = bytes(int(bits[12 + 8 * i: 20 + 8 * i], 2) for i in range(length))
    return data.decode("utf-8")


# ---------------------------------------------------------------------------
# 4. Генератор — щоб робити свої тестові матриці в тому ж форматі (H, маска 0)
# ---------------------------------------------------------------------------
DATA_CODEWORDS = 9        # версія 1-H: 9 байтів даних
EC_CODEWORDS = 17         #             + 17 байтів корекції = 26
FORMAT_H_MASK0 = "001011010001001"   # 15 бітів формат-інформації для H + маска 0


def gf_mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def reed_solomon(data, degree):
    divisor = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            divisor[j] = gf_mul(divisor[j], root)
            if j + 1 < degree:
                divisor[j] ^= divisor[j + 1]
        root = gf_mul(root, 0x02)
    result = [0] * degree
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i in range(degree):
            result[i] ^= gf_mul(divisor[i], factor)
    return result


def encode(text):
    data = text.encode("utf-8")
    bits = "0100" + format(len(data), "08b") + "".join(format(b, "08b") for b in data)
    if len(bits) > DATA_CODEWORDS * 8:
        raise ValueError(f"Забагато даних: {len(data)} байтів, влазить максимум 7")
    bits += "0" * min(4, DATA_CODEWORDS * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    codewords = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]                    # байти-заповнювачі по черзі
    i = 0
    while len(codewords) < DATA_CODEWORDS:
        codewords.append(pad[i % 2])
        i += 1
    codewords += reed_solomon(codewords, EC_CODEWORDS)
    bits = "".join(format(b, "08b") for b in codewords)

    m = [[0] * SIZE for _ in range(SIZE)]
    for top, left in ((0, 0), (0, SIZE - 7), (SIZE - 7, 0)):      # шукачі 7x7
        for dr in range(7):
            for dc in range(7):
                ring = max(abs(dr - 3), abs(dc - 3))
                m[top + dr][left + dc] = int(ring != 2)
    for i in range(8, SIZE - 8):                                     # синхронізація
        m[6][i] = m[i][6] = int(i % 2 == 0)
    m[SIZE - 8][8] = 1                                               # темний модуль
    f = FORMAT_H_MASK0                                               # формат, 2 копії
    for i, (r, c) in enumerate([(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7),
                                (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]):
        m[r][c] = int(f[i])
    for i in range(7):
        m[SIZE - 1 - i][8] = int(f[i])
    for i in range(7, 15):
        m[8][SIZE - 15 + i] = int(f[i])
    for (r, c), bit in zip(data_positions(), bits):
        m[r][c] = int(bit) ^ mask0(r, c)
    return m


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")   # щоб "█" друкувалось у консолі Windows

    # рядки 0..8 з тесту викладача: збігаються з нашим генератором у всіх
    # службових модулях (шукачі, синхронізація, формат H + маска 0)
    teacher_top = [
        [1, 1, 1, 1, 1, 1, 1, 0, 1],
        [1, 0, 0, 0, 0, 0, 1, 0, 0],
        [1, 0, 1, 1, 1, 0, 1, 0, 0],
        [1, 0, 1, 1, 1, 0, 1, 0, 1],
        [1, 0, 1, 1, 1, 0, 1, 0, 0],
        [1, 0, 0, 0, 0, 0, 1, 0, 0],
        [1, 1, 1, 1, 1, 1, 1, 0, 1],
        [0, 0, 0, 0, 0, 0, 0, 0, 0],
        [0, 0, 1, 0, 1, 1, 1, 0, 1],
    ]
    qrcode = encode("Warrior")
    assert [row[:9] for row in qrcode[:9]] == teacher_top
    for row in qrcode:
        print(" ".join("█" if x else "·" for x in row))
    assert scanner(qrcode) == "Warrior"

    # байти корекції не читаються: зіпсуємо всю ліву частину — текст той самий
    broken = [row[:] for row in qrcode]
    for r in range(9, SIZE):
        for c in range(9, 15):
            broken[r][c] ^= 1
    assert scanner(broken) == "Warrior"

    for text in ["", "a", "Hello", "1234567", "Привіт"[:3]]:
        assert scanner(encode(text)) == text
    try:
        encode("12345678")                # 8 байтів — у версію 1-H не влазить
        assert False
    except ValueError:
        pass
    print("OK")
