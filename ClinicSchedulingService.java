import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.Map;

public class ClinicSchedulingService {

    public static void main(String[] args) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress(8080), 0);
        server.createContext("/evaluate-slot", new SlotEvaluationHandler());
        server.setExecutor(null);
        System.out.println("Innocent Souls Java ClinicSchedulingService running on http://localhost:8080/evaluate-slot");
        server.start();
    }

    static class SlotEvaluationHandler implements HttpHandler {
        @Override
        public void handle(HttpExchange exchange) throws IOException {
            if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
                sendJson(exchange, 405, "{\"error\":\"Method not allowed\"}");
                return;
            }

            String body = readBody(exchange.getRequestBody());
            Map<String, String> fields = parseSimpleJson(body);

            String department = fields.getOrDefault("department", "opd").toLowerCase();
            String preferredDateStr = fields.getOrDefault("preferred_date", "");
            int currentBookings = Math.max(0, parseIntSafe(fields.getOrDefault("current_bookings", "0"), 0));

            LocalDate date;
            try {
                date = LocalDate.parse(preferredDateStr);
            } catch (Exception e) {
                sendJson(exchange, 400, "{\"error\":\"Invalid date format. Use YYYY-MM-DD.\"}");
                return;
            }

            if (date.getDayOfWeek() == DayOfWeek.SUNDAY) {
                String json = "{\"status\":\"closed_sunday\",\"slot_window\":\"Closed on Sundays\",\"accepted\":false,\"daily_capacity\":0,\"current_bookings\":" + currentBookings + ",\"remaining_slots\":0}";
                sendJson(exchange, 200, json);
                return;
            }

            int maxDailySlots = getDailyCapacity(department);
            String slotWindow = getSlotWindow(department);
            boolean hasCapacity = currentBookings < maxDailySlots;
            int remainingSlots = Math.max(0, maxDailySlots - currentBookings - (hasCapacity ? 1 : 0));
            String status = hasCapacity ? "pending_confirmation" : "waitlisted";

            String responseJson = String.format(
                "{\"accepted\":%s,\"status\":\"%s\",\"slot_window\":\"%s\",\"daily_capacity\":%d,\"current_bookings\":%d,\"remaining_slots\":%d}",
                hasCapacity, status, escapeJson(slotWindow), maxDailySlots, currentBookings, remainingSlots
            );
            sendJson(exchange, 200, responseJson);
        }

        private int getDailyCapacity(String department) {
            switch (department) {
                case "opd":
                    return 40;
                case "in_patient":
                    return 15;
                case "maternity":
                    return 12;
                case "theater":
                    return 6;
                case "antenatal":
                    return 25;
                case "laboratory":
                    return 35;
                case "scanning":
                    return 20;
                default:
                    return 30;
            }
        }

        private String getSlotWindow(String department) {
            switch (department) {
                case "laboratory":
                    return "07:30 - 11:30 (Morning lab & fasting window)";
                case "scanning":
                    return "08:30 - 15:30";
                case "antenatal":
                    return "08:00 - 13:00";
                case "theater":
                    return "09:00 - 15:00 (Pre-op confirmation required)";
                case "in_patient":
                case "maternity":
                    return "24-hour ward / maternity coverage (Scheduled admission window 08:00 - 17:00)";
                default:
                    return "08:00 - 17:00";
            }
        }

        private int parseIntSafe(String raw, int fallback) {
            try {
                return Integer.parseInt(raw.trim());
            } catch (Exception e) {
                return fallback;
            }
        }

        private String readBody(InputStream is) throws IOException {
            return new String(is.readAllBytes(), StandardCharsets.UTF_8);
        }

        private Map<String, String> parseSimpleJson(String json) {
            Map<String, String> map = new HashMap<>();
            String cleaned = json.trim();
            if (cleaned.startsWith("{")) cleaned = cleaned.substring(1);
            if (cleaned.endsWith("}")) cleaned = cleaned.substring(0, cleaned.length() - 1);
            if (cleaned.isBlank()) return map;

            for (String pair : cleaned.split(",")) {
                String[] parts = pair.split(":", 2);
                if (parts.length == 2) {
                    String key = parts[0].trim().replace("\"", "");
                    String val = parts[1].trim().replace("\"", "");
                    map.put(key, val);
                }
            }
            return map;
        }

        private String escapeJson(String s) {
            return s.replace("\\", "\\\\").replace("\"", "\\\"");
        }

        private void sendJson(HttpExchange exchange, int code, String json) throws IOException {
            byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", "application/json; charset=UTF-8");
            exchange.sendResponseHeaders(code, bytes.length);
            try (OutputStream os = exchange.getResponseBody()) {
                os.write(bytes);
            }
        }
    }
}
