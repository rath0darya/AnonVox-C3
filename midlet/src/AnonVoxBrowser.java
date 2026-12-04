import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.IOException;
import java.util.Vector;
import javax.microedition.io.Connector;
import javax.microedition.io.HttpConnection;
import javax.microedition.io.HttpsConnection;
import javax.microedition.lcdui.Canvas;
import javax.microedition.lcdui.Command;
import javax.microedition.lcdui.CommandListener;
import javax.microedition.lcdui.Display;
import javax.microedition.lcdui.Font;
import javax.microedition.lcdui.Graphics;
import javax.microedition.lcdui.TextBox;
import javax.microedition.lcdui.TextField;
import javax.microedition.midlet.MIDlet;
import javax.microedition.midlet.MIDletStateChangeException;

public final class AnonVoxBrowser extends MIDlet implements CommandListener {
    private Display display;
    private BrowserCanvas browser;
    private TextBox addressBox;
    private Command goCommand = new Command("Go", Command.OK, 1);
    private Command backCommand = new Command("Back", Command.BACK, 2);
    private Command exitCommand = new Command("Exit", Command.EXIT, 3);
    private Command openCommand = new Command("Open", Command.OK, 1);
    private Command cancelCommand = new Command("Cancel", Command.BACK, 2);
    private String currentUrl = "http://example.com/";
    private final Vector history = new Vector();

    public void startApp() throws MIDletStateChangeException {
        if (display == null) {
            display = Display.getDisplay(this);
            browser = new BrowserCanvas();
            browser.addCommand(goCommand);
            browser.addCommand(backCommand);
            browser.addCommand(exitCommand);
            browser.setCommandListener(this);
            addressBox = new TextBox("Enter address", currentUrl, 240, TextField.URL);
            addressBox.addCommand(openCommand);
            addressBox.addCommand(cancelCommand);
            addressBox.setCommandListener(this);
        }
        display.setCurrent(browser);
        if (browser.getPageText() == null) navigate(currentUrl, false);
    }

    public void pauseApp() { }
    public void destroyApp(boolean unconditional) throws MIDletStateChangeException { }

    public void commandAction(Command command, javax.microedition.lcdui.Displayable screen) {
        if (screen == addressBox) {
            if (command == openCommand) {
                String entered = addressBox.getString();
                if (entered != null && entered.length() > 0) navigate(normalizeUrl(entered), true);
                else display.setCurrent(browser);
            } else display.setCurrent(browser);
            return;
        }
        if (command == goCommand) {
            addressBox.setString(currentUrl);
            display.setCurrent(addressBox);
        } else if (command == backCommand) {
            if (history.size() > 0) {
                currentUrl = (String) history.elementAt(history.size() - 1);
                history.removeElementAt(history.size() - 1);
                navigate(currentUrl, false);
            }
        } else if (command == exitCommand) notifyDestroyed();
    }

    private String normalizeUrl(String value) {
        String s = value.trim();
        if (s.indexOf("://") < 0) s = "http://" + s;
        return s;
    }

    private void navigate(final String url, final boolean saveHistory) {
        currentUrl = url;
        browser.setPageText("Loading " + url + " ...");
        display.setCurrent(browser);
        Thread worker = new Thread(new Runnable() {
            public void run() {
                String result;
                try {
                    result = fetchPage(url);
                    if (saveHistory && history.size() < 20) history.addElement(url);
                } catch (Exception e) {
                    result = "Could not load page.\n\n" + safeMessage(e)
                           + "\n\nThe handset may not support this site's TLS version, "
                           + "certificate, cipher suite or protocol.";
                }
                browser.setPageText(result);
                display.setCurrent(browser);
            }
        });
        worker.start();
    }

    private String safeMessage(Exception e) {
        String m = e.getMessage();
        return (m == null || m.length() == 0) ? e.toString() : m;
    }

    private String fetchPage(String initialUrl) throws IOException {
        String url = initialUrl;
        for (int redirects = 0; redirects <= 5; redirects++) {
            HttpConnection connection = null;
            InputStream in = null;
            try {
                if (url.startsWith("https://"))
                    connection = (HttpsConnection) Connector.open(url, Connector.READ, true);
                else if (url.startsWith("http://"))
                    connection = (HttpConnection) Connector.open(url, Connector.READ, true);
                else throw new IOException("Only HTTP and HTTPS page URLs are supported.");

                connection.setRequestMethod(HttpConnection.GET);
                connection.setRequestProperty("User-Agent", "AnonVoxBrowser/0.1 (Java ME)");
                connection.setRequestProperty("Accept", "text/html,text/plain,*/*");
                connection.setRequestProperty("Connection", "close");

                int status = connection.getResponseCode();
                if (status == HttpConnection.HTTP_MOVED_PERM
                        || status == HttpConnection.HTTP_MOVED_TEMP
                        || status == HttpConnection.HTTP_SEE_OTHER
                        || status == 307 || status == 308) {
                    String location = connection.getHeaderField("Location");
                    if (location == null) throw new IOException("Redirect without Location header.");
                    url = resolveUrl(url, location);
                    continue;
                }
                if (status < 200 || status >= 300) throw new IOException("HTTP status " + status);

                String type = connection.getHeaderField("Content-Type");
                if (type != null && type.toLowerCase().indexOf("text/") < 0
                        && type.toLowerCase().indexOf("html") < 0
                        && type.toLowerCase().indexOf("xml") < 0) {
                    return "This URL returned a file, not a text page.\n\nContent-Type: " + type
                         + "\nFile downloading is not included in this build.";
                }
                in = connection.openInputStream();
                return HtmlText.toText(new String(readLimited(in, 192 * 1024), "UTF-8"));
            } finally {
                if (in != null) try { in.close(); } catch (Exception ignored) { }
                if (connection != null) try { connection.close(); } catch (Exception ignored) { }
            }
        }
        throw new IOException("Too many redirects.");
    }

    private byte[] readLimited(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[1024];
        int total = 0;
        int n;
        while ((n = in.read(buffer)) != -1) {
            total += n;
            if (total > limit) throw new IOException("Page exceeds 192 KiB safety limit.");
            out.write(buffer, 0, n);
        }
        return out.toByteArray();
    }

    private String resolveUrl(String base, String location) {
        if (location.startsWith("http://") || location.startsWith("https://")) return location;
        int scheme = base.indexOf("://");
        int hostEnd = base.indexOf('/', scheme + 3);
        String origin = hostEnd < 0 ? base : base.substring(0, hostEnd);
        if (location.startsWith("/")) return origin + location;
        int last = base.lastIndexOf('/');
        if (last < scheme + 3) return base + "/" + location;
        return base.substring(0, last + 1) + location;
    }

    private static final class HtmlText {
        static String toText(String html) {
            StringBuffer out = new StringBuffer();
            boolean inTag = false, inScript = false, inStyle = false;
            StringBuffer tag = new StringBuffer();
            for (int i = 0; i < html.length(); i++) {
                char c = html.charAt(i);
                if (!inTag && c == '<') { inTag = true; tag.setLength(0); continue; }
                if (inTag) {
                    if (c == '>') {
                        String t = tag.toString().toLowerCase().trim();
                        if (t.startsWith("script")) inScript = true;
                        if (t.startsWith("/script")) inScript = false;
                        if (t.startsWith("style")) inStyle = true;
                        if (t.startsWith("/style")) inStyle = false;
                        if (!inScript && !inStyle && (t.startsWith("br") || t.startsWith("/p")
                                || t.startsWith("/div") || t.startsWith("/li")
                                || t.startsWith("/h") || t.startsWith("hr")
                                || t.startsWith("/tr"))) appendBreak(out);
                        inTag = false;
                    } else if (tag.length() < 80) tag.append(c);
                    continue;
                }
                if (!inScript && !inStyle) {
                    if (c == '&') {
                        int semi = html.indexOf(';', i);
                        if (semi > i && semi - i < 10) {
                            String decoded = decodeEntity(html.substring(i + 1, semi));
                            if (decoded != null) { out.append(decoded); i = semi; continue; }
                        }
                    }
                    out.append(c);
                }
            }
            return cleanWhitespace(out.toString());
        }
        private static void appendBreak(StringBuffer b) {
            int n = b.length();
            if (n > 0 && b.charAt(n - 1) != '\n') b.append('\n');
        }
        private static String decodeEntity(String e) {
            if (e.equals("amp")) return "&";
            if (e.equals("lt")) return "<";
            if (e.equals("gt")) return ">";
            if (e.equals("quot")) return "\"";
            if (e.equals("apos") || e.equals("#39")) return "'";
            if (e.equals("nbsp") || e.equals("#160")) return " ";
            return null;
        }
        private static String cleanWhitespace(String s) {
            StringBuffer b = new StringBuffer();
            boolean space = false, newline = false;
            for (int i = 0; i < s.length(); i++) {
                char c = s.charAt(i);
                if (c == '\r' || c == '\t') c = ' ';
                if (c == '\n') {
                    while (b.length() > 0 && b.charAt(b.length() - 1) == ' ') b.setLength(b.length() - 1);
                    if (!newline) b.append('\n');
                    newline = true; space = false;
                } else if (c == ' ') {
                    if (!space && !newline) b.append(' ');
                    space = true;
                } else { b.append(c); space = false; newline = false; }
            }
            return b.toString().trim();
        }
    }

    private static final class BrowserCanvas extends Canvas {
        private String pageText;
        private String[] lines = new String[0];
        private int scroll;
        private Font font = Font.getFont(Font.FACE_SYSTEM, Font.STYLE_PLAIN, Font.SIZE_SMALL);

        protected void paint(Graphics g) {
            int w = getWidth(), h = getHeight();
            g.setColor(255, 255, 255); g.fillRect(0, 0, w, h);
            g.setColor(0, 0, 0); g.setFont(font);
            g.drawString("AnonVox Browser", 2, 1, Graphics.TOP | Graphics.LEFT);
            g.drawLine(0, font.getHeight() + 3, w, font.getHeight() + 3);
            int y = font.getHeight() + 6, lineH = font.getHeight() + 1;
            int visible = (h - y - 15) / lineH;
            for (int i = scroll; i < lines.length && i < scroll + visible; i++) {
                g.drawString(lines[i], 2, y, Graphics.TOP | Graphics.LEFT); y += lineH;
            }
            g.drawLine(0, h - 13, w, h - 13);
            g.drawString("Up/Down: scroll   5: top", 2, h - 12, Graphics.TOP | Graphics.LEFT);
        }
        void setPageText(String text) {
            pageText = text;
            lines = wrap(text == null ? "" : text, getWidth() - 4);
            scroll = 0; repaint();
        }
        String getPageText() { return pageText; }
        protected void keyPressed(int keyCode) {
            int action = getGameAction(keyCode);
            int visible = (getHeight() - font.getHeight() - 25) / (font.getHeight() + 1);
            if (action == UP && scroll > 0) scroll--;
            else if (action == DOWN && scroll + visible < lines.length) scroll++;
            else if (keyCode == KEY_NUM5) scroll = 0;
            repaint();
        }
        private String[] wrap(String text, int maxWidth) {
            Vector v = new Vector();
            int start = 0;
            while (start < text.length()) {
                int end = start, lastSpace = -1;
                while (end < text.length()
                        && font.stringWidth(text.substring(start, end + 1)) <= maxWidth) {
                    if (text.charAt(end) == ' ' || text.charAt(end) == '\n') lastSpace = end;
                    end++;
                }
                if (end == start) end++;
                if (end < text.length() && lastSpace >= start) end = lastSpace + 1;
                v.addElement(text.substring(start, end).trim());
                start = end;
                while (start < text.length()
                        && (text.charAt(start) == ' ' || text.charAt(start) == '\n')) start++;
            }
            String[] result = new String[v.size()];
            v.copyInto(result);
            return result;
        }
    }
}
