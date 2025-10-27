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
  Alert,
} from '@mui/material';
import { createTheme, ThemeProvider } from '@mui/material/styles';
import SendIcon from '@mui/icons-material/Send';
import PersonIcon from '@mui/icons-material/Person';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import LocationOnIcon from '@mui/icons-material/LocationOn';
import HomeWorkIcon from '@mui/icons-material/HomeWork';
import PriceChangeIcon from '@mui/icons-material/PriceChange';
import CheckCircleOutlineIcon from '@mui/icons-material/CheckCircleOutline';
import BuildIcon from '@mui/icons-material/Build';

// Update this to point to your Render backend
const API_BASE_URL = 'https://property-chat-search-1.onrender.com';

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
      fontSize: '0.95rem',
    },
    subtitle1: {
      fontSize: '0.85rem',
      color: '#777',
    },
  },
  components: {
    MuiCard: {
      styleOverrides: {
        root: {
          transition: 'transform 0.2s ease-in-out, box-shadow 0.2s ease-in-out',
          '&:hover': {
            transform: 'translateY(-5px)',
            boxShadow: '0 8px 16px rgba(0,0,0,0.15)',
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
  const [connectionError, setConnectionError] = useState(false);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Check backend health on mount
  useEffect(() => {
    const checkBackend = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/`);
        if (res.ok) {
          setConnectionError(false);
        }
      } catch (e) {
        console.error('Backend connection failed:', e);
        setConnectionError(true);
      }
    };
    checkBackend();
  }, []);

  async function send() {
    if (!input.trim()) return;

    const userMsg = { role: 'user', text: input };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);
    setConnectionError(false);

    try {
      const res = await fetch(`${API_BASE_URL}/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: input, top_k: 10 }),
      });

      if (!res.ok) {
        throw new Error(`HTTP error! Status: ${res.status}`);
      }

      const data = await res.json();
      
      // Handle both search results and LLM chat responses
      const bot = {
        role: 'assistant',
        text: data.summary,
        cards: data.cards || [],
        llm_response: data.llm_response || null,
        response_type: data.response_type || 'search_results',
        filters: data.filters || {}
      };
      
      setMessages((m) => [...m, bot]);
    } catch (e) {
      console.error('Search failed:', e);
      setConnectionError(true);
      setMessages((m) => [
        ...m,
        {
          role: 'assistant',
          text: 'Sorry — the search failed. The backend service might be starting up (this can take 30-60 seconds on Render free tier). Please try again in a moment.',
          error: true
        }
      ]);
    } finally {
      setLoading(false);
      setInput('');
    }
  }

  const renderMessage = (m, i) => (
    <Box key={i} sx={{ mb: 3 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
        <Avatar sx={{ bgcolor: m.role === 'user' ? 'primary.main' : 'secondary.main', mr: 1 }}>
          {m.role === 'user' ? <PersonIcon /> : <SmartToyIcon />}
        </Avatar>
        <Typography variant="subtitle1" sx={{ fontWeight: m.role === 'user' ? 600 : 700 }}>
          {m.role === 'user' ? 'You' : 'AI Assistant'}
        </Typography>
      </Box>
      
      <Paper
        variant="outlined"
        sx={{
          p: 2,
          ml: m.role === 'user' ? 6 : 0,
          mr: m.role === 'assistant' ? 6 : 0,
          bgcolor: m.role === 'user' ? '#e3f2fd' : '#ffffff',
          borderRadius: m.role === 'user' ? '20px 20px 0 20px' : '20px 20px 20px 0',
          borderColor: m.role === 'user' ? 'primary.light' : 'grey.300',
        }}
      >
        {m.error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {m.text}
          </Alert>
        )}
        
        {!m.error && (
          <>
            <Typography variant="body1" sx={{ mb: m.llm_response || (m.cards && m.cards.length > 0) ? 2 : 0 }}>
              {m.text}
            </Typography>

            {/* Display LLM chat response if present */}
            {m.llm_response && (
              <Paper 
                elevation={0} 
                sx={{ 
                  p: 2, 
                  bgcolor: 'grey.50', 
                  borderLeft: '4px solid',
                  borderColor: 'secondary.main',
                  mb: 2 
                }}
              >
                <Typography variant="body2" sx={{ fontStyle: 'italic' }}>
                  {m.llm_response}
                </Typography>
              </Paper>
            )}

            {/* Display property cards if present */}
            {m.cards && m.cards.length > 0 && (
              <Box sx={{ mt: 2 }}>
                <Typography variant="h6" gutterBottom sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                  <HomeWorkIcon /> Properties Found ({m.cards.length})
                </Typography>
                <Grid container spacing={2}>
                  {m.cards.map((c, idx) => (
                    <Grid item xs={12} sm={6} md={4} key={idx}>
                      <Card elevation={2} sx={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
                        <CardContent sx={{ flexGrow: 1 }}>
                          <Typography variant="h6" component="div" sx={{ mb: 1.5, fontWeight: 600, color: 'primary.main' }}>
                            {c.title || 'Property'}
                          </Typography>
                          
                          <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                            <LocationOnIcon sx={{ fontSize: 18, mr: 0.5, color: 'text.secondary' }} />
                            <Typography variant="body2" color="text.secondary">
                              {c.city_locality || 'Location not specified'}
                            </Typography>
                          </Box>
                          
                          {c.project_name && (
                            <Typography variant="body2" color="text.secondary" sx={{ mb: 1, fontStyle: 'italic' }}>
                              Project: {c.project_name}
                            </Typography>
                          )}
                          
                          <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                            <HomeWorkIcon sx={{ fontSize: 18, mr: 0.5, color: 'text.secondary' }} />
                            <Chip 
                              label={c.bhk || 'N/A'} 
                              size="small" 
                              color="primary" 
                              variant="outlined"
                            />
                          </Box>
                          
                          <Box sx={{ display: 'flex', alignItems: 'center', mb: 1 }}>
                            <PriceChangeIcon sx={{ fontSize: 18, mr: 0.5, color: 'text.secondary' }} />
                            <Chip 
                              label={c.price || 'Price not listed'} 
                              size="small" 
                              color="success"
                            />
                          </Box>
                          
                          <Box sx={{ display: 'flex', alignItems: 'center', mb: 1.5 }}>
                            {c.possession_status === 'Ready' ? (
                              <CheckCircleOutlineIcon sx={{ fontSize: 18, mr: 0.5, color: 'success.main' }} />
                            ) : (
                              <BuildIcon sx={{ fontSize: 18, mr: 0.5, color: 'warning.main' }} />
                            )}
                            <Chip 
                              label={c.possession_status || 'Unknown'} 
                              size="small" 
                              color={c.possession_status === 'Ready' ? 'success' : 'warning'}
                              variant="outlined"
                            />
                          </Box>
                          
                          {c.amenities && c.amenities.length > 0 && (
                            <Box sx={{ mt: 1, mb: 1.5 }}>
                              <Typography variant="caption" sx={{ fontWeight: 600, display: 'block', mb: 0.5 }}>
                                Amenities:
                              </Typography>
                              <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                                {c.amenities.slice(0, 3).map((amenity, aIdx) => (
                                  <Chip 
                                    key={aIdx} 
                                    label={amenity} 
                                    size="small" 
                                    variant="outlined"
                                  />
                                ))}
                              </Box>
                            </Box>
                          )}
                          
                          <Link
                            href={c.cta}
                            target="_blank"
                            rel="noopener noreferrer"
                            sx={{ 
                              mt: 'auto',
                              display: 'inline-block',
                              fontWeight: 600,
                              textDecoration: 'none',
                              '&:hover': {
                                textDecoration: 'underline'
                              }
                            }}
                          >
                            View Details →
                          </Link>
                        </CardContent>
                      </Card>
                    </Grid>
                  ))}
                </Grid>
              </Box>
            )}
          </>
        )}
      </Paper>
    </Box>
  );

  return (
    <ThemeProvider theme={theme}>
      <Container maxWidth="lg" sx={{ py: 4, bgcolor: 'background.default', minHeight: '100vh' }}>
        <Paper elevation={3} sx={{ p: 3, borderRadius: '16px' }}>
          <Box sx={{ textAlign: 'center', mb: 3 }}>
            <Typography variant="h4" component="h1" gutterBottom sx={{ color: 'primary.dark', fontWeight: 700 }}>
              🏠 Property Search Assistant
            </Typography>
            <Typography variant="subtitle1" color="text.secondary">
              AI-powered property search with natural language queries
            </Typography>
            {connectionError && (
              <Alert severity="warning" sx={{ mt: 2, maxWidth: 600, mx: 'auto' }}>
                Backend service is warming up. This may take 30-60 seconds on first request.
              </Alert>
            )}
          </Box>

          <Box
            sx={{
              border: '1px solid #e0e0e0',
              borderRadius: '12px',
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
                <SmartToyIcon sx={{ fontSize: 64, color: 'primary.light', mb: 2 }} />
                <Typography variant="h6" gutterBottom>
                  Start your property search!
                </Typography>
                <Typography variant="body2" sx={{ mb: 2 }}>
                  Try queries like:
                </Typography>
                <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1, alignItems: 'center' }}>
                  <Chip label="2BHK under ₹1.5 Cr in Mumbai" variant="outlined" />
                  <Chip label="Ready to move apartments in Pune" variant="outlined" />
                  <Chip label="3BHK in Chembur with parking" variant="outlined" />
                  <Chip label="What are the best areas to buy property in Pune?" variant="outlined" />
                </Box>
              </Box>
            )}
            {messages.map(renderMessage)}
            {loading && (
              <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', mt: 2 }}>
                <CircularProgress size={24} sx={{ mr: 1 }} />
                <Typography variant="body2" color="text.secondary">
                  Searching properties...
                </Typography>
              </Box>
            )}
            <div ref={messagesEndRef} />
          </Box>

          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <TextField
              fullWidth
              variant="outlined"
              placeholder="Ask anything about properties or search: e.g., 2BHK under ₹1.2 Cr in Pune near Kharadi"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === 'Enter' && !loading) {
                  send();
                }
              }}
              sx={{
                '& .MuiOutlinedInput-root': {
                  borderRadius: '28px',
                  bgcolor: '#fff',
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
                borderRadius: '28px',
                minWidth: '110px',
                py: '12px',
                px: 3,
              }}
            >
              {loading ? 'Sending' : 'Send'}
            </Button>
          </Box>
        </Paper>
      </Container>
    </ThemeProvider>
  );
}
