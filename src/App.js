import React, { useState, useRef, useEffect } from 'react';
import {
  Container,
  Box,
  TextField,
  Button,
  Typography,
  Paper,
  CircularProgress,
  Grid,
  Card,
  CardContent,
  Chip,
  Avatar,
  Link,
  IconButton,
} from '@mui/material';
import { createTheme, ThemeProvider } from '@mui/material/styles';
import SendIcon from '@mui/icons-material/Send';
import PersonIcon from '@mui/icons-material/Person';
import ComputerIcon from '@mui/icons-material/Computer';
import LocationOnIcon from '@mui/icons-material/LocationOn';
import HomeWorkIcon from '@mui/icons-material/HomeWork';
import PriceChangeIcon from '@mui/icons-material/PriceChange';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import BuildIcon from '@mui/icons-material/Build'; // For 'Under Construction'

// Define a custom MUI theme
const theme = createTheme({
  palette: {
    primary: {
      main: '#1976d2',
    },
    secondary: {
      main: '#dc004e',
    },
    background: {
      default: '#f4f6f8',
    },
  },
  typography: {
    h5: {
      fontWeight: 600,
    },
    body1: {
      fontSize: '0.9rem',
    },
    subtitle1: {
      fontSize: '0.8rem',
      color: '#777',
    },
  },
  components: {
    MuiCard: {
      styleOverrides: {
        root: {
          transition: 'transform 0.2s ease-in-out',
          '&:hover': {
            transform: 'translateY(-5px)',
          },
        },
      },
    },
  },
});

export default function App() {
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef(null);

  // Scroll to the bottom of the messages container whenever messages update
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  async function send() {
    if (!input.trim()) return;

    const userMsg = { role: 'user', text: input };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);

    try {
      const res = await fetch('/search', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: input, top_k: 10 }),
      });

      if (!res.ok) {
        throw new Error(`HTTP error! Status: ${res.status}`);
      }

      const j = await res.json();
      const bot = { role: 'assistant', text: j.summary, cards: j.cards };
      setMessages((m) => [...m, bot]);
    } catch (e) {
      console.error('Search failed:', e);
      setMessages((m) => [...m, { role: 'assistant', text: 'Sorry — search failed. Please try again later.' }]);
    } finally {
      setLoading(false);
      setInput('');
    }
  }

  const renderMessage = (m, i) => (
    <Box key={i} sx={{ mb: 3 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
        <Avatar sx={{ bgcolor: m.role === 'user' ? 'primary.main' : 'secondary.main', mr: 1 }}>
          {m.role === 'user' ? <PersonIcon /> : <ComputerIcon />}
        </Avatar>
        <Typography variant="subtitle1" sx={{ fontWeight: m.role === 'user' ? 600 : 700 }}>
          {m.role === 'user' ? 'You' : 'Assistant'}
        </Typography>
      </Box>
      <Paper
        variant="outlined"
        sx={{
          p: 2,
          ml: m.role === 'user' ? 6 : 0, // Indent user message slightly
          mr: m.role === 'assistant' ? 6 : 0, // Indent assistant message slightly
          bgcolor: m.role === 'user' ? '#e3f2fd' : '#ffffff', // Light blue for user, white for bot
          borderRadius: m.role === 'user' ? '20px 20px 0 20px' : '20px 20px 20px 0',
          borderColor: m.role === 'user' ? 'primary.light' : 'grey.300',
        }}
      >
        <Typography variant="body1">{m.text}</Typography>
        {m.cards && m.cards.length > 0 && (
          <Box sx={{ mt: 2 }}>
            <Typography variant="h6" gutterBottom>
              Explore Properties:
            </Typography>
            <Grid container spacing={2}>
              {m.cards.map((c, idx) => (
                <Grid item xs={12} sm={6} md={4} key={idx}>
                  <Card elevation={2} sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
                    <CardContent sx={{ flexGrow: 1 }}>
                      <Typography variant="h6" component="div" sx={{ mb: 1, fontWeight: 600 }}>
                        {c.title || 'N/A'}
                      </Typography>
                      <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                        <LocationOnIcon sx={{ fontSize: 16, mr: 0.5, color: 'text.secondary' }} />
                        <Typography variant="body2" color="text.secondary">
                          {c.city_locality || 'N/A'}
                        </Typography>
                      </Box>
                      <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                        <HomeWorkIcon sx={{ fontSize: 16, mr: 0.5, color: 'text.secondary' }} />
                        <Typography variant="body2">
                          BHK: <Chip label={c.bhk || 'N/A'} size="small" sx={{ ml: 0.5 }} />
                        </Typography>
                      </Box>
                      <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                        <PriceChangeIcon sx={{ fontSize: 16, mr: 0.5, color: 'text.secondary' }} />
                        <Typography variant="body2">
                          Price: <Chip label={c.price || 'N/A'} size="small" sx={{ ml: 0.5 }} />
                        </Typography>
                      </Box>
                      <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                        {c.possession_status === 'Ready' ? (
                          <CheckCircleOutlineIcon sx={{ fontSize: 16, mr: 0.5, color: 'success.main' }} />
                        ) : (
                          <BuildIcon sx={{ fontSize: 16, mr: 0.5, color: 'warning.main' }} />
                        )}
                        <Typography variant="body2">
                          Status: <Chip label={c.possession_status || 'Unknown'} size="small" sx={{ ml: 0.5 }} />
                        </Typography>
                      </Box>
                      {c.amenities && c.amenities.length > 0 && (
                        <Box sx={{ mt: 1 }}>
                          <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                            Amenities:
                          </Typography>
                          {c.amenities.map((amenity, aIdx) => (
                            <Chip key={aIdx} label={amenity} size="small" sx={{ mr: 0.5, mb: 0.5 }} />
                          ))}
                        </Box>
                      )}
                      <Link
                        href={c.cta}
                        target="_blank" // Open in new tab
                        rel="noopener noreferrer" // Security best practice for target="_blank"
                        sx={{ mt: 2, display: 'inline-block' }}
                      >
                        View Project
                      </Link>
                    </CardContent>
                  </Card>
                </Grid>
              ))}
            </Grid>
          </Box>
        )}
      </Paper>
    </Box>
  );

  return (
    <ThemeProvider theme={theme}>
      <Container maxWidth="md" sx={{ py: 4, bgcolor: 'background.default', minHeight: '100vh' }}>
        <Paper elevation={3} sx={{ p: 3, borderRadius: '12px' }}>
          <Typography variant="h4" component="h1" gutterBottom align="center" sx={{ mb: 3, color: 'primary.dark' }}>
            Property Chat + Search
            <Typography variant="subtitle1" color="text.secondary">
              (AI-powered prototype)
            </Typography>
          </Typography>

          <Box
            sx={{
              border: '1px solid #e0e0e0',
              borderRadius: '8px',
              p: 2,
              minHeight: 450,
              maxHeight: 600,
              overflowY: 'auto',
              mb: 3,
              bgcolor: 'grey.50',
            }}
          >
            {messages.length === 0 && (
              <Box sx={{ textAlign: 'center', mt: 10, color: 'text.secondary' }}>
                <Typography variant="h6">Start your property search!</Typography>
                <Typography variant="body2">
                  Try "2BHK under ₹1.5 Cr in Mumbai" or "Ready to move apartments in Bangalore"
                </Typography>
              </Box>
            )}
            {messages.map(renderMessage)}
            {loading && (
              <Box sx={{ display: 'flex', justifyContent: 'center', mt: 2 }}>
                <CircularProgress size={24} />
                <Typography variant="body2" sx={{ ml: 1, color: 'text.secondary' }}>
                  Searching...
                </Typography>
              </Box>
            )}
            <div ref={messagesEndRef} />
          </Box>

          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <TextField
              fullWidth
              variant="outlined"
              placeholder="Search: e.g. 2BHK under ₹1.2 Cr in Pune near Kharadi"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === 'Enter' && !loading) {
                  send();
                }
              }}
              sx={{
                '& .MuiOutlinedInput-root': {
                  borderRadius: '25px',
                  bgcolor: '#fff',
                  pr: 0.5, // Space for the send button if we put it inside
                },
              }}
            />
            <Button
              variant="contained"
              color="primary"
              onClick={send}
              disabled={loading || !input.trim()}
              endIcon={loading ? <CircularProgress color="inherit" size={20} /> : <SendIcon />}
              sx={{
                borderRadius: '25px',
                minWidth: '100px', // Ensure button has a decent width
                py: '10px',
              }}
            >
              Send
            </Button>
          </Box>
        </Paper>
      </Container>
    </ThemeProvider>
  );
}