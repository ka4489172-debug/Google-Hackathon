import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

export default function ModePicker() {
  const router = useRouter();

  return (
    <View style={styles.container}>
      <Text style={styles.title}>GreenWave</Text>
      <Text style={styles.tagline}>
        Emergency ambulance corridor — pick a mode to begin.
      </Text>

      <Pressable
        style={[styles.button, styles.driverButton]}
        onPress={() => router.push('/(driver)')}
      >
        <Text style={styles.buttonTitle}>Driver mode</Text>
        <Text style={styles.buttonSub}>I'm on the road. Show me alerts.</Text>
      </Pressable>

      <Pressable
        style={[styles.button, styles.dispatcherButton]}
        onPress={() => router.push('/(dispatcher)')}
      >
        <Text style={styles.buttonTitle}>Dispatcher mode</Text>
        <Text style={styles.buttonSub}>Spawn a dispatch. Watch the corridor open.</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0f1115',
    padding: 24,
    justifyContent: 'center',
    gap: 16,
  },
  title: {
    color: '#7be0b3',
    fontSize: 48,
    fontWeight: '700',
    marginBottom: 4,
  },
  tagline: {
    color: '#a3a8b2',
    fontSize: 15,
    marginBottom: 24,
  },
  button: {
    borderRadius: 14,
    padding: 20,
    gap: 4,
  },
  driverButton: { backgroundColor: '#1a4a3a' },
  dispatcherButton: { backgroundColor: '#243042' },
  buttonTitle: { color: '#fff', fontSize: 20, fontWeight: '600' },
  buttonSub: { color: '#cfd2d8', fontSize: 13 },
});
