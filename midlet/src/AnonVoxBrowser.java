import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.IOException;
import java.util.Vector;
import javax.microedition.io.Connector;
import javax.microedition.io.HttpConnection;
import javax.microedition.lcdui.*;
import javax.microedition.midlet.MIDlet;
import javax.microedition.midlet.MIDletStateChangeException;

public final class AnonVoxBrowser extends MIDlet implements CommandListener {
    private static final String DEFAULT_GATEWAY = "http://anonvox-c3-api.onrender.com";
    private Display display;
    private BrowserCanvas browser;
    private TextBox addressBox;
    private TextField gatewayField;
    private Form settingsForm;
    private ChoiceGroup networkChoice;
    private String currentUrl = "https://example.com/";
    private String gateway = DEFAULT_GATEWAY;
    private String networkMode = "AUTO";
    private final Vector history = new Vector();

    private final Command goCommand = new Command("Go", Command.OK, 1);
    private final Command backCommand = new Command("Back", Command.BACK, 2);
    private final Command settingsCommand = new Command("Settings", Command.SCREEN, 3);
    private final Command exitCommand = new Command("Exit", Command.EXIT, 4);
    private final Command openCommand = new Command("Open", Command.OK, 1);
    private final Command saveCommand = new Command("Save", Command.OK, 1);
    private final Command cancelCommand = new Command("Cancel", Command.BACK, 2);

    public void startApp() throws MIDletStateChangeException {
        if (display == null) {
            display = Display.getDisplay(this);
            browser = new BrowserCanvas();
            browser.addCommand(goCommand);
            browser.addCommand(backCommand);
            browser.addCommand(settingsCommand);
            browser.addCommand(exitCommand);
            browser.setCommandListener(this);
            addressBox = new TextBox("Website address", currentUrl, 240, TextField.URL);
            addressBox.addCommand(openCommand);
            addressBox.addCommand(cancelCommand);
            addressBox.setCommandListener(this);
            loadSettings();
            buildSettings();
        }
        display.setCurrent(browser);
        if (browser.getPageText() == null) navigate(currentUrl, false);
    }

    public void pauseApp() { }
    public void destroyApp(boolean unconditional) throws MIDletStateChangeException { }

    public void commandAction(Command command, Displayable screen) {
        if (screen == addressBox) {
            if (command == openCommand) {
                String entered = addressBox.getString();
                if (entered != null && entered.length() > 0) navigate(normalizeUrl(entered), true);
                else display.setCurrent(browser);
            } else display.setCurrent(browser);
            return;
        }
        if (screen == settingsForm) {
            if (command == saveCommand) {
                gateway = normalizeGateway(gatewayField.getString());
                int selected = networkChoice.getSelectedIndex();
                networkMode = selected == 1 ? "WIFI" : selected == 2 ? "MOBILE" : selected == 3 ? "ASK" : "AUTO";
                saveSettings();
                display.setCurrent(browser);
                browser.setPageText("Settings saved.\n\nGateway: " + gateway
                    + "\nConnection preference: " + networkLabel()
                    + "\n\nNote: the handset's Java ME network manager controls the actual bearer.");
            } else display.setCurrent(browser);
            return;
        }
        if (command == goCommand) {
            addressBox.setString(currentUrl);
            display.setCurrent(addressBox);
        } else if (command == settingsCommand) {
            gatewayField.setString(gateway);
            selectNetworkChoice();
            display.setCurrent(settingsForm);
        } else if (command == backCommand) {
            if (history.size() > 0) {
                currentUrl = (String) history.elementAt(history.size() - 1);
                history.removeElementAt(history.size() - 1);
                navigate(currentUrl, false);
            }
        } else if (command == exitCommand) notifyDestroyed();
    }

    private void buildSettings() {
        settingsForm = new Form("ANONVOX Settings");
        gatewayField = new TextField("Gateway HTTP address", gateway, 180, TextField.URL);
        networkChoice = new ChoiceGroup("Internet connection", ChoiceGroup.EXCLUSIVE);
        networkChoice.append("Automatic (Wi-Fi preferred)", null);
        networkChoice.append("Wi-Fi only", null);
        networkChoice.append("Mobile data only", null);
        networkChoice.append("Ask / handset selection", null);
        settingsForm.append(gatewayField);
        settingsForm.append(networkChoice);
        settingsForm.append("Connection choices are preferences. Standard MIDP does not expose a portable API to force Wi-Fi versus packet data; handset firmware/network settings decide the actual route.");
        settingsForm.addCommand(saveCommand);
        settingsForm.addCommand(cancelCommand);
        settingsForm.setCommandListener(this);
    }

    private void selectNetworkChoice() {
        int i = networkMode.equals("WIFI") ? 1 : networkMode.equals("MOBILE") ? 2 : networkMode.equals("ASK") ? 3 : 0;
        networkChoice.setSelectedIndex(i, true);
    }
    private String networkLabel() {
        return networkMode.equals("WIFI") ? "Wi-Fi only (requested)"
             : networkMode.equals("MOBILE") ? "Mobile data only (requested)"
             : networkMode.equals("ASK") ? "Ask handset (requested)" : "Automatic / Wi-Fi preferred";
    }
    private String normalizeGateway(String value) {
        String s = value.trim();
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        if (!(s.startsWith("http://") || s.startsWith("https://"))) s = "http://" + s;
        return s;
    }
    private String normalizeUrl(String value) {
        String s = value.trim();
        if (s.indexOf("://") < 0) s = "https://" + s;
        if (!(s.startsWith("http://") || s.startsWith("https://"))) return "https://example.com/";
        return s;
    }

    private void navigate(final String url, final boolean saveHistory) {
        currentUrl = url;
        browser.setPageText("Connecting to ANONVOX gateway...\n" + url);
        display.setCurrent(browser);
        Thread worker = new Thread(new Runnable() {
            public void run() {
                String result;
                try {
                    result = fetchThroughGateway(url);
                    if (saveHistory && history.size() < 30) history.addElement(url);
                } catch (Exception e) {
                    result = "Could not load page.\n\n" + safeMessage(e)
                        + "\n\nCheck gateway address, phone network settings and internet access.";
                }
                browser.setPageText(result);
                display.setCurrent(browser);
            }
        });
        worker.start();
    }

    private String fetchThroughGateway(String destination) throws IOException {
        String encoded = encodeUrl(destination);
        String gatewayUrl = gateway + "/browse?url=" + encoded;
        HttpConnection connection = null;
        InputStream in = null;
        try {
            connection = (HttpConnection) Connector.open(gatewayUrl, Connector.READ, true);
            connection.setRequestMethod(HttpConnection.GET);
            connection.setRequestProperty("User-Agent", "AnonVoxC3/1.0 JavaME");
            connection.setRequestProperty("Accept", "text/html,text/plain");
            connection.setRequestProperty("Connection", "close");
            int status = connection.getResponseCode();
            if (status < 200 || status >= 300) throw new IOException("Gateway HTTP " + status);
            in = connection.openInputStream();
            String html = new String(readLimited(in, 192 * 1024), "UTF-8");
            return HtmlText.toText(html);
        } finally {
            if (in != null) try { in.close(); } catch (Exception ignored) { }
            if (connection != null) try { connection.close(); } catch (Exception ignored) { }
        }
    }

    private String encodeUrl(String value) {
        StringBuffer out = new StringBuffer();
        byte[] bytes;
        try { bytes = value.getBytes("UTF-8"); }
        catch (Exception e) { bytes = value.getBytes(); }
        for (int i = 0; i < bytes.length; i++) {
            int c = bytes[i] & 255;
            if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '~') {
                out.append((char)c);
            } else {
                out.append('%');
                String hex = "0123456789ABCDEF";
                out.append(hex.charAt((c >> 4) & 15));
                out.append(hex.charAt(c & 15));
            }
        }
        return out.toString();
    }

    private byte[] readLimited(InputStream in, int limit) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buffer = new byte[512];
        int total = 0, n;
        while ((n = in.read(buffer)) != -1) {
            total += n;
            if (total > limit) throw new IOException("Page exceeds 192 KiB handset limit.");
            out.write(buffer, 0, n);
        }
        return out.toByteArray();
    }

    private String safeMessage(Exception e) {
        String m = e.getMessage();
        return m == null || m.length() == 0 ? e.toString() : m;
    }

    private void loadSettings() {
        try {
            javax.microedition.rms.RecordStore rs = javax.microedition.rms.RecordStore.openRecordStore("AnonVoxCfg", true);
            if (rs.getNumRecords() > 0) {
                String s = new String(rs.getRecord(1), "UTF-8");
                int cut = s.indexOf('\n');
                if (cut > 0) {
                    gateway = s.substring(0, cut);
                    networkMode = s.substring(cut + 1);
                }
            }
            rs.closeRecordStore();
        } catch (Exception ignored) { }
    }
    private void saveSettings() {
        try {
            javax.microedition.rms.RecordStore rs = javax.microedition.rms.RecordStore.openRecordStore("AnonVoxCfg", true);
            byte[] data = (gateway + "\n" + networkMode).getBytes("UTF-8");
            if (rs.getNumRecords() == 0) rs.addRecord(data, 0, data.length);
            else rs.setRecord(1, data, 0, data.length);
            rs.closeRecordStore();
        } catch (Exception ignored) { }
    }

    private static final class HtmlText {
        static String toText(String source) {
            StringBuffer out = new StringBuffer();
            boolean tag = false, script = false, style = false;
            StringBuffer t = new StringBuffer();
            for (int i = 0; i < source.length(); i++) {
                char c = source.charAt(i);
                if (!tag && c == '<') { tag = true; t.setLength(0); continue; }
                if (tag) {
                    if (c == '>') {
                        String x = t.toString().toLowerCase().trim();
                        if (x.startsWith("script")) script = true;
                        if (x.startsWith("/script")) script = false;
                        if (x.startsWith("style")) style = true;
                        if (x.startsWith("/style")) style = false;
                        if (!script && !style && (x.startsWith("br") || x.startsWith("/p")
                                || x.startsWith("/div") || x.startsWith("/li")
                                || x.startsWith("/h") || x.startsWith("/tr"))) out.append('\n');
                        tag = false;
                    } else if (t.length() < 80) t.append(c);
                    continue;
                }
                if (!script && !style) {
                    if (c == '&') {
                        int semi = source.indexOf(';', i);
                        if (semi > i && semi - i < 8) {
                            String e = source.substring(i + 1, semi);
                            String d = e.equals("amp") ? "&" : e.equals("lt") ? "<" :
                                e.equals("gt") ? ">" : e.equals("quot") ? "\"" :
                                e.equals("nbsp") ? " " : null;
                            if (d != null) { out.append(d); i = semi; continue; }
                        }
                    }
                    out.append(c);
                }
            }
            return out.toString();
        }
    }

    private static final class BrowserCanvas extends Canvas {
        private String pageText;
        private String[] lines = new String[0];
        private int scroll;
        private Font font = Font.getFont(Font.FACE_SYSTEM, Font.STYLE_PLAIN, Font.SIZE_SMALL);
        protected void paint(Graphics g) {
            int w=getWidth(), h=getHeight();
            g.setColor(255,255,255); g.fillRect(0,0,w,h);
            g.setColor(0,0,0); g.setFont(font);
            g.drawString("ANONVOX C3",2,1,Graphics.TOP|Graphics.LEFT);
            g.drawLine(0,font.getHeight()+3,w,font.getHeight()+3);
            int y=font.getHeight()+6, lineH=font.getHeight()+1;
            int visible=(h-y-15)/lineH;
            for(int i=scroll;i<lines.length && i<scroll+visible;i++){
                g.drawString(lines[i],2,y,Graphics.TOP|Graphics.LEFT); y+=lineH;
            }
            g.drawLine(0,h-13,w,h-13);
            g.drawString("UP/DOWN scroll  5 top",2,h-12,Graphics.TOP|Graphics.LEFT);
        }
        void setPageText(String text) {
            pageText=text; lines=wrap(text==null?"":text,getWidth()-4); scroll=0; repaint();
        }
        String getPageText(){return pageText;}
        protected void keyPressed(int keyCode) {
            int action=getGameAction(keyCode);
            int visible=(getHeight()-font.getHeight()-25)/(font.getHeight()+1);
            if(action==UP && scroll>0) scroll--;
            else if(action==DOWN && scroll+visible<lines.length) scroll++;
            else if(keyCode==KEY_NUM5) scroll=0;
            repaint();
        }
        private String[] wrap(String s,int max) {
            Vector v=new Vector(); int start=0;
            while(start<s.length()){
                int end=start,last=-1;
                while(end<s.length() && font.stringWidth(s.substring(start,end+1))<=max){
                    if(s.charAt(end)==' '||s.charAt(end)=='\n') last=end;
                    end++;
                }
                if(end==start) end++;
                if(end<s.length()&&last>=start) end=last+1;
                v.addElement(s.substring(start,end).trim()); start=end;
                while(start<s.length()&&(s.charAt(start)==' '||s.charAt(start)=='\n'))start++;
            }
            String[] a=new String[v.size()]; v.copyInto(a); return a;
        }
    }
}
